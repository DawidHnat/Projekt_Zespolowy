"""Standalone WEBFLEET synchronization worker process (SCRUM-106 / SCRUM-124)."""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
import os
import signal
import sys
import tempfile
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

from app.core.config import ConfigurationError, SmtpSettings, WebfleetSettings, load_environment
from app.core.database import make_engine
from app.core.observability import (
    MetricsRegistry,
    bind_correlation_id,
    current_correlation_id,
    write_worker_sync_events,
)
from app.core.settings import Settings
from app.modules.fleet.sync import account_key, minimum_sync_interval, sync_worker

DEFAULT_HEARTBEAT_PATH = Path(tempfile.gettempdir()) / "fleet-flow-sync-worker.heartbeat"
IDLE_HEARTBEAT_SECONDS = 30
logger = logging.getLogger("fleet_flow.sync.worker")


def heartbeat_path_from_env(values: dict[str, str] | None = None) -> Path:
    source = values if values is not None else os.environ
    raw = source.get("WORKER_HEARTBEAT_PATH", "").strip()
    return Path(raw) if raw else DEFAULT_HEARTBEAT_PATH


def metrics_path_from_env(values: dict[str, str] | None = None) -> Path | None:
    source = values if values is not None else os.environ
    raw = source.get("WORKER_METRICS_PATH", "").strip()
    return Path(raw) if raw else None


def max_heartbeat_age_seconds(interval_seconds: int) -> int:
    return max(minimum_sync_interval(interval_seconds) * 3, 180)


def log_worker_event(event: str, **fields: str | int | bool) -> None:
    payload = {
        "event": event,
        "event_id": uuid4().hex,
        "correlation_id": current_correlation_id(),
        **fields,
    }
    logger.info(json.dumps(payload, sort_keys=True))


def write_heartbeat(path: Path, mode: str, *, now: datetime | None = None) -> None:
    timestamp = (now or datetime.now(UTC)).isoformat()
    payload = json.dumps({"mode": mode, "updated_at": timestamp}, sort_keys=True)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_name(f"{path.name}.{os.getpid()}.tmp")
    tmp_path.write_text(payload, encoding="utf-8")
    os.replace(tmp_path, path)


def check_worker_health(
    path: Path,
    *,
    max_age_seconds: int = 180,
    now: datetime | None = None,
) -> tuple[bool, str]:
    if not path.is_file():
        return False, "missing_heartbeat"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        updated_at = datetime.fromisoformat(data["updated_at"])
        mode = data.get("mode")
    except (OSError, ValueError, KeyError, TypeError):
        return False, "invalid_heartbeat"
    if mode not in ("active", "idle"):
        return False, "invalid_heartbeat"
    current = now or datetime.now(UTC)
    if updated_at.tzinfo is None:
        updated_at = updated_at.replace(tzinfo=UTC)
    age = (current - updated_at).total_seconds()
    if age < -5 or age > max_age_seconds:
        return False, "stale_heartbeat"
    return True, mode


async def evaluate_deadlines_idle(engine, settings: Settings) -> None:
    """SCRUM-69: deadline cases follow the calendar also when WEBFLEET sync is disabled."""
    try:
        from app.modules.analytics.deadlines import evaluate_deadlines_once

        await asyncio.to_thread(
            evaluate_deadlines_once, engine, account_key(settings.webfleet_account)
        )
    except Exception:
        # Same separate logger as in the active loop; idle mode keeps running.
        logging.getLogger("fleet_flow.deadlines").warning(
            json.dumps({"event": "deadline_evaluation_failed", "event_id": uuid4().hex})
        )


async def run_worker(
    *,
    settings: Settings | None = None,
    webfleet: WebfleetSettings | None = None,
    engine=None,
    stop_event: asyncio.Event | None = None,
    heartbeat_path: Path | None = None,
    metrics_path: Path | None = None,
    once: bool = False,
) -> int:
    env = load_environment()
    settings = settings or Settings.from_environment(env)
    hb_path = heartbeat_path or heartbeat_path_from_env(env)
    resolved_metrics_path = metrics_path or metrics_path_from_env(env)
    stop = stop_event or asyncio.Event()

    smtp_settings = (
        SmtpSettings.from_environment(env) if settings.alert_email_dispatch_enabled else None
    )

    def _dispatch_alert_emails(db_engine) -> None:
        if smtp_settings is None:
            return
        from app.modules.analytics.email_alerts import dispatch_once_for_worker

        try:
            counts = dispatch_once_for_worker(db_engine, smtp_settings, limit=10)
            if any(counts.values()):
                log_worker_event("alert_email_dispatch", **counts)
        except Exception:
            logger.warning("alert_email_dispatch_failed")

    with bind_correlation_id(None):
        if not settings.sync_enabled:
            log_worker_event("webfleet_worker_idle", reason="sync_disabled")
            write_heartbeat(hb_path, "idle")
            owns_engine = engine is None
            engine = engine or make_engine(settings)
            interval = minimum_sync_interval(settings.sync_interval_seconds)
            loop = asyncio.get_running_loop()
            try:
                # Without WEBFLEET the worker still evaluates deadlines and bounded email dispatch.
                await evaluate_deadlines_idle(engine, settings)
                if smtp_settings is not None:
                    await asyncio.to_thread(_dispatch_alert_emails, engine)
                last_evaluation = loop.time()
                if once:
                    log_worker_event("webfleet_worker_stopped", mode="idle")
                    return 0
                while not stop.is_set():
                    try:
                        await asyncio.wait_for(stop.wait(), timeout=IDLE_HEARTBEAT_SECONDS)
                    except TimeoutError:
                        write_heartbeat(hb_path, "idle")
                        if loop.time() - last_evaluation >= interval:
                            await evaluate_deadlines_idle(engine, settings)
                            if smtp_settings is not None:
                                await asyncio.to_thread(_dispatch_alert_emails, engine)
                            last_evaluation = loop.time()
            finally:
                if owns_engine:
                    engine.dispose()
            log_worker_event("webfleet_worker_stopped", mode="idle")
            return 0

        webfleet = webfleet or WebfleetSettings.from_environment(env)
        owns_engine = engine is None
        engine = engine or make_engine(settings)
        metrics = MetricsRegistry()
        log_worker_event(
            "webfleet_worker_started",
            interval_seconds=settings.sync_interval_seconds,
            once=once,
        )

        def _flush_metrics() -> None:
            if resolved_metrics_path is not None:
                try:
                    write_worker_sync_events(
                        resolved_metrics_path, metrics.snapshot_counters()["sync_events"]
                    )
                except OSError:
                    logger.warning("worker_metrics_write_failed")

        def _on_heartbeat(mode: str) -> None:
            write_heartbeat(hb_path, mode)
            _flush_metrics()

        async def _email_dispatch_loop() -> None:
            interval = minimum_sync_interval(settings.sync_interval_seconds)
            while not stop.is_set():
                await asyncio.to_thread(_dispatch_alert_emails, engine)
                if once:
                    return
                try:
                    await asyncio.wait_for(stop.wait(), timeout=interval)
                except TimeoutError:
                    continue

        dispatch_task = (
            asyncio.create_task(_email_dispatch_loop()) if smtp_settings is not None else None
        )
        try:
            await sync_worker(
                engine,
                webfleet,
                settings.sync_interval_seconds,
                stale_seconds=settings.stale_seconds,
                metrics=metrics,
                stop_event=stop,
                on_heartbeat=_on_heartbeat,
                max_cycles=1 if once else None,
            )
        finally:
            if dispatch_task is not None:
                if not dispatch_task.done():
                    dispatch_task.cancel()
                try:
                    await dispatch_task
                except asyncio.CancelledError:
                    pass
            _flush_metrics()
            if owns_engine:
                engine.dispose()
            log_worker_event("webfleet_worker_stopped", mode="active")
    return 0


def _install_signal_handlers(loop: asyncio.AbstractEventLoop, stop_event: asyncio.Event) -> None:
    def _request_stop(*_args) -> None:
        loop.call_soon_threadsafe(stop_event.set)

    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(sig, stop_event.set)
        except NotImplementedError:
            signal.signal(sig, _request_stop)


async def _serve(*, once: bool, heartbeat_path: Path | None) -> int:
    stop_event = asyncio.Event()
    _install_signal_handlers(asyncio.get_running_loop(), stop_event)
    return await run_worker(stop_event=stop_event, heartbeat_path=heartbeat_path, once=once)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Fleet-Flow standalone WEBFLEET sync worker")
    parser.add_argument("--once", action="store_true", help="Run a single sync cycle and exit")
    parser.add_argument(
        "--healthcheck",
        action="store_true",
        help="Verify that the worker heartbeat is fresh and exit 0/1",
    )
    parser.add_argument("--heartbeat-path", type=Path, default=None)
    args = parser.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format="%(message)s")

    if args.healthcheck:
        env = load_environment()
        hb_path = args.heartbeat_path or heartbeat_path_from_env(env)
        try:
            interval = int(env.get("SYNC_INTERVAL_SECONDS", "60"))
        except ValueError:
            interval = 60
        healthy, status = check_worker_health(
            hb_path, max_age_seconds=max_heartbeat_age_seconds(interval)
        )
        print(f"{'OK' if healthy else 'FAIL'} worker_health={status}")
        return 0 if healthy else 1

    try:
        return asyncio.run(_serve(once=args.once, heartbeat_path=args.heartbeat_path))
    except ConfigurationError as error:
        print(f"CONFIGURATION_ERROR: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
