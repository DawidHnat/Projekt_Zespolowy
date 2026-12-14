import time
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.core.config import WebfleetSettings, load_environment
from app.core.database import make_engine, make_sessions
from app.core.errors import register_handlers
from app.core.observability import (
    CORRELATION_HEADER,
    MetricsRegistry,
    bind_correlation_id,
    bind_metrics,
    log_http_server_error,
    route_template,
)
from app.core.observability import router as observability_router
from app.core.settings import Settings
from app.modules.analytics.email_alerts import router as email_alerts_router
from app.modules.analytics.router import router as analytics_router
from app.modules.audit.router import router as audit_router
from app.modules.auth.accounts import router as accounts_router
from app.modules.auth.profile import router as profile_router
from app.modules.auth.reset import router as reset_router
from app.modules.auth.router import router as auth_router
from app.modules.drivers.access_logs import protect_driver_access_logs
from app.modules.drivers.photos import router as driver_photos_router
from app.modules.drivers.router import router as drivers_router
from app.modules.fleet.clamav import ClamAVScanner
from app.modules.fleet.documents import (
    PrivateAttachmentStore,
    UnconfiguredAttachmentStore,
    UnconfiguredMalwareScanner,
)
from app.modules.fleet.router import router as fleet_router
from app.modules.fleet.search import router as search_router
from app.modules.fuel_cards.router import router as fuel_cards_router
from app.modules.maintenance.entries import router as maintenance_entries_router
from app.modules.maintenance.router import router as maintenance_router
from app.modules.preferences.router import router as preferences_router
from app.modules.privacy.erasure import router as privacy_erasure_router
from app.modules.privacy.export import router as privacy_export_router
from app.modules.privacy.retention import router as privacy_retention_router
from app.modules.trips.dictionary import router as trip_dictionary_router
from app.modules.trips.file_routes import router as trip_file_router
from app.modules.trips.file_upload import router as trip_upload_router
from app.modules.trips.ledger import router as trip_ledger_router
from app.modules.trips.router import router as trips_router


def create_app(settings: Settings | None = None, *, engine=None) -> FastAPI:
    settings = settings or Settings.from_environment()
    engine = engine or make_engine(settings)
    metrics = MetricsRegistry()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        if settings.sync_enabled:
            # Load WEBFLEET credentials for manual refresh only; periodic sync
            # runs in the standalone app.sync_worker process (SCRUM-106).
            app.state.webfleet_settings = WebfleetSettings.from_environment(load_environment())
        try:
            yield
        finally:
            engine.dispose()

    app = FastAPI(
        title="Fleet-Flow",
        version="0.1.0",
        lifespan=lifespan,
        docs_url="/docs" if settings.local_api_docs else None,
        redoc_url="/redoc" if settings.local_api_docs else None,
        openapi_url="/openapi.json" if settings.local_api_docs else None,
        swagger_ui_oauth2_redirect_url="/docs/oauth2-redirect" if settings.local_api_docs else None,
    )
    app.state.settings = settings
    app.state.engine = engine
    app.state.sessions = make_sessions(engine)
    app.state.webfleet_settings = None
    app.state.metrics = metrics
    app.state.attachment_store = (
        PrivateAttachmentStore(settings.upload_storage_dir)
        if settings.upload_storage_configured and settings.upload_storage_dir
        else UnconfiguredAttachmentStore()
    )
    app.state.malware_scanner = (
        ClamAVScanner(settings.clamav_host, settings.clamav_port, settings.clamav_timeout_seconds)
        if settings.clamav_host
        else UnconfiguredMalwareScanner()
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(settings.origins),
        allow_credentials=True,
        allow_methods=["DELETE", "GET", "POST", "PATCH", "PUT"],
        allow_headers=["Content-Type", CORRELATION_HEADER, "X-Upload-Filename"],
        expose_headers=[CORRELATION_HEADER, "Content-Disposition", "ETag"],
    )
    register_handlers(app)
    app.include_router(auth_router)
    app.include_router(accounts_router)
    protect_driver_access_logs()
    app.include_router(drivers_router)
    app.include_router(driver_photos_router)
    app.include_router(reset_router)
    app.include_router(profile_router)
    app.include_router(fleet_router)
    app.include_router(search_router)
    app.include_router(analytics_router)
    app.include_router(email_alerts_router)
    app.include_router(maintenance_router)
    app.include_router(maintenance_entries_router)
    app.include_router(fuel_cards_router)
    app.include_router(trip_dictionary_router)
    # Static /trips/ledger and /trips/manual are registered before /trips/{trip_id}.
    app.include_router(trip_ledger_router)
    app.include_router(trip_file_router)
    app.include_router(trip_upload_router)
    app.include_router(trips_router)
    app.include_router(preferences_router)
    app.include_router(privacy_erasure_router)
    app.include_router(privacy_export_router)
    app.include_router(privacy_retention_router)
    app.include_router(observability_router)
    app.include_router(audit_router)

    @app.middleware("http")
    async def private_responses(request: Request, call_next):
        started = time.perf_counter()
        with (
            bind_correlation_id(request.headers.get(CORRELATION_HEADER)) as cid,
            bind_metrics(metrics),
        ):
            request.state.correlation_id = cid
            try:
                response = await call_next(request)
            except Exception:
                duration_ms = (time.perf_counter() - started) * 1000.0
                matched = route_template(request)
                metrics.record_http(request.method, matched, 500, duration_ms)
                log_http_server_error(request.method, matched, 500, cid)
                return JSONResponse(
                    {
                        "error": {
                            "code": "INTERNAL_ERROR",
                            "message": "Wystąpił błąd serwera",
                            "correlation_id": cid,
                        }
                    },
                    status_code=500,
                    headers={
                        CORRELATION_HEADER: cid,
                        "Cache-Control": "no-store",
                        "X-Content-Type-Options": "nosniff",
                    },
                )
            duration_ms = (time.perf_counter() - started) * 1000.0
            matched = route_template(request)
            metrics.record_http(request.method, matched, response.status_code, duration_ms)
            if response.status_code >= 500:
                log_http_server_error(request.method, matched, response.status_code, cid)
            response.headers[CORRELATION_HEADER] = cid
            response.headers["Cache-Control"] = "no-store"
            response.headers["X-Content-Type-Options"] = "nosniff"
            return response

    @app.get("/api/health/live")
    def live():
        return {"status": "ok"}

    @app.get("/api/health/ready")
    def ready():
        try:
            with engine.connect() as connection:
                connection.execute(text("SELECT 1"))
        except SQLAlchemyError:
            return JSONResponse({"status": "unavailable"}, status_code=503)
        return {"status": "ok"}

    return app
