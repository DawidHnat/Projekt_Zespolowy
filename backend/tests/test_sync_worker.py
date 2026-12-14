"""SCRUM-106 / SCRUM-124: standalone WEBFLEET sync worker lifecycle, isolation and health."""

from __future__ import annotations

import asyncio
import json
import os
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select, text
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from app import sync_worker as worker_cli
from app.core.config import WebfleetSettings
from app.core.models import Driver, Measurement, SyncState, Vehicle
from app.core.settings import Settings
from app.main import create_app
from app.modules.drivers.models import DriverAssignment
from app.modules.fleet import sync


def _test_settings(*, sync_enabled: bool = False, interval: int = 60) -> Settings:
    return Settings(
        database_url="postgresql+psycopg://user:pass@127.0.0.1:5432/fleet_flow",
        origins=("http://127.0.0.1:5173",),
        sync_enabled=sync_enabled,
        sync_interval_seconds=interval,
        webfleet_account="synthetic-account",
    )


def _fake_webfleet() -> WebfleetSettings:
    return WebfleetSettings(
        account="synthetic-account",
        username="synthetic-user",
        password="synthetic-password-secret",
        api_key="synthetic-api-key-secret",
    )


def test_api_lifespan_does_not_start_background_sync_scheduler(monkeypatch):
    started = []

    async def fail_if_called(*_args, **_kwargs):
        started.append(True)

    monkeypatch.setattr(sync, "sync_worker", fail_if_called)
    monkeypatch.setattr(
        WebfleetSettings, "from_environment", classmethod(lambda cls, _env=None: _fake_webfleet())
    )

    engine = create_engine("sqlite:///:memory:")
    app = create_app(_test_settings(sync_enabled=True), engine=engine)
    with TestClient(app) as client:
        assert client.get("/api/health/live").status_code == 200
        assert app.state.webfleet_settings is not None
        assert app.state.webfleet_settings.account == "synthetic-account"
    assert started == []


def test_run_worker_idle_mode_writes_heartbeat_and_stops_cleanly(tmp_path, caplog):
    heartbeat = tmp_path / "worker.hb"
    stop_event = asyncio.Event()

    async def scenario():
        task = asyncio.create_task(
            worker_cli.run_worker(
                settings=_test_settings(sync_enabled=False),
                stop_event=stop_event,
                heartbeat_path=heartbeat,
            )
        )
        await asyncio.sleep(0.05)
        stop_event.set()
        return await task

    with caplog.at_level("INFO", logger="fleet_flow.sync.worker"):
        code = asyncio.run(scenario())

    assert code == 0
    healthy, mode = worker_cli.check_worker_health(heartbeat, max_age_seconds=180)
    assert healthy is True
    assert mode == "idle"
    events = [
        json.loads(r.message)["event"] for r in caplog.records if r.name == "fleet_flow.sync.worker"
    ]
    assert events == ["webfleet_worker_idle", "webfleet_worker_stopped"]


def test_run_worker_active_mode_runs_cycle_updates_heartbeat_and_disposes_engine(
    tmp_path, monkeypatch, caplog
):
    heartbeat = tmp_path / "worker.hb"
    calls = []
    disposed = []

    class FakeEngine:
        def dispose(self):
            disposed.append(True)

    def fake_sync_once(engine, wf, *, sync_interval_seconds, stale_seconds):
        calls.append((sync_interval_seconds, stale_seconds, wf.account))
        return "ok"

    monkeypatch.setattr(sync, "sync_once", fake_sync_once)
    monkeypatch.setattr(worker_cli, "make_engine", lambda _settings: FakeEngine())

    with caplog.at_level("INFO", logger="fleet_flow.sync.worker"):
        code = asyncio.run(
            worker_cli.run_worker(
                settings=_test_settings(sync_enabled=True, interval=60),
                webfleet=_fake_webfleet(),
                heartbeat_path=heartbeat,
                once=True,
            )
        )

    assert code == 0
    assert calls == [(60, 900, "synthetic-account")]
    assert disposed == [True]
    healthy, mode = worker_cli.check_worker_health(heartbeat, max_age_seconds=180)
    assert healthy is True
    assert mode == "active"
    assert "synthetic-password-secret" not in caplog.text
    assert "synthetic-api-key-secret" not in caplog.text
    events = [
        json.loads(r.message)["event"] for r in caplog.records if r.name == "fleet_flow.sync.worker"
    ]
    assert events == ["webfleet_worker_started", "webfleet_worker_stopped"]


def test_check_worker_health_and_cli_detect_stopped_worker(tmp_path):
    heartbeat = tmp_path / "worker.hb"
    now = datetime(2026, 12, 2, 16, 0, tzinfo=UTC)

    assert worker_cli.check_worker_health(heartbeat, now=now) == (False, "missing_heartbeat")

    heartbeat.write_text("{not-json", encoding="utf-8")
    assert worker_cli.check_worker_health(heartbeat, now=now) == (False, "invalid_heartbeat")

    worker_cli.write_heartbeat(heartbeat, "active", now=now - timedelta(seconds=240))
    assert worker_cli.check_worker_health(heartbeat, max_age_seconds=180, now=now) == (
        False,
        "stale_heartbeat",
    )
    assert worker_cli.main(["--healthcheck", "--heartbeat-path", str(heartbeat)]) == 1

    worker_cli.write_heartbeat(heartbeat, "active")
    assert worker_cli.check_worker_health(heartbeat, max_age_seconds=180) == (True, "active")
    assert worker_cli.main(["--healthcheck", "--heartbeat-path", str(heartbeat)]) == 0


def test_worker_sync_events_are_exported_to_api_observability_metrics(tmp_path, monkeypatch):
    from app.core.observability import active_metrics, collect_metrics_snapshot, render_prometheus

    heartbeat = tmp_path / "worker.hb"
    metrics_file = tmp_path / "worker.metrics.json"

    class FakeEngine:
        def dispose(self):
            pass

    def fake_sync_once(engine, wf, *, sync_interval_seconds, stale_seconds):
        active_metrics().record_sync_event("timeout")
        return "timeout"

    monkeypatch.setattr(sync, "sync_once", fake_sync_once)
    monkeypatch.setattr(worker_cli, "make_engine", lambda _settings: FakeEngine())

    code = asyncio.run(
        worker_cli.run_worker(
            settings=_test_settings(sync_enabled=True, interval=60),
            webfleet=_fake_webfleet(),
            heartbeat_path=heartbeat,
            metrics_path=metrics_file,
            once=True,
        )
    )
    assert code == 0

    engine = create_engine("sqlite:///:memory:")
    app = create_app(_test_settings(sync_enabled=False), engine=engine)
    app.state.worker_metrics_path = metrics_file
    snapshot = collect_metrics_snapshot(app)
    assert snapshot["sync"]["events_total"]["timeout"] == 1
    prom = render_prometheus(snapshot)
    assert 'fleet_flow_sync_events_total{code="timeout"} 1' in prom


def test_postgres_multi_instance_workers_share_lock_cooldown_and_preserve_local_drivers():
    url = os.environ.get("TEST_DATABASE_URL", "")
    if not url.startswith("postgresql"):
        pytest.skip("PostgreSQL TEST_DATABASE_URL required for advisory-lock worker test")

    engine = create_engine(url)
    webfleet = _fake_webfleet()
    source = sync.account_key(webfleet.account)
    now = datetime(2026, 12, 2, 16, 30, tzinfo=UTC)
    provider_reads = []
    read_lock = threading.Lock()
    barrier = threading.Barrier(2)

    class FakeClient:
        def __init__(self, _settings):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_exc):
            return None

        async def fetch_vehicles(self):
            with read_lock:
                provider_reads.append("vehicles")
            return [
                {
                    "objectuid": "wf-worker-1",
                    "objectname": "Auto Worker 1",
                    "objectno": "W1",
                    "licenseplatenumber": "GD 10601",
                    "vehicletype": "van",
                }
            ]

        async def fetch_objects(self):
            with read_lock:
                provider_reads.append("objects")
            return [
                {
                    "objectuid": "wf-worker-1",
                    "latitude_mdeg": 54352000,
                    "longitude_mdeg": 18646600,
                    "odometer": 123450,
                    "ignition": 1,
                    "standstill": 0,
                    "speed": 42,
                    "pos_time": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
                }
            ]

    with Session(engine) as session:
        veh_ids = select(Vehicle.id).where(Vehicle.source_account == source)
        session.query(Measurement).filter(Measurement.vehicle_id.in_(veh_ids)).delete(
            synchronize_session=False
        )
        session.query(SyncState).filter(SyncState.source_account == source).delete()
        session.query(Vehicle).filter(Vehicle.source_account == source).delete()
        driver = Driver(
            display_name="Jan Workerowy",
            first_name="Jan",
            last_name="Workerowy",
            active=True,
        )
        session.add(driver)
        session.commit()
        driver_id = driver.id

    def run_instance():
        barrier.wait()
        return sync.sync_once(
            engine,
            webfleet,
            client_factory=FakeClient,
            now=now,
            sync_interval_seconds=60,
        )

    try:
        # A separate database connection owns the source lock, then disconnects.
        # NullPool physically closes the connection instead of retaining the lock.
        lock_owner = create_engine(url, poolclass=NullPool)
        try:
            with lock_owner.connect() as connection:
                assert connection.execute(
                    text("SELECT pg_try_advisory_lock(:key)"),
                    {"key": sync.source_lock_id(source)},
                ).scalar()
                connection.commit()
                assert (
                    sync.sync_once(
                        engine,
                        webfleet,
                        client_factory=FakeClient,
                        now=now,
                        sync_interval_seconds=60,
                    )
                    == "busy"
                )
                assert provider_reads == []
        finally:
            lock_owner.dispose()

        # The disconnected owner's lock must no longer prevent a successful cycle.
        with ThreadPoolExecutor(max_workers=2) as pool:
            f1 = pool.submit(run_instance)
            f2 = pool.submit(run_instance)
            results = sorted([f1.result(), f2.result()])

        assert results in (["busy", "ok"], ["ok", "rate_limited"])
        assert provider_reads == ["vehicles", "objects"]

        with Session(engine) as session:
            vehicle = session.scalar(select(Vehicle).where(Vehicle.source_account == source))
            assert vehicle is not None
            vehicle_id = vehicle.id
            assignment = DriverAssignment(
                driver_id=driver_id, vehicle_id=vehicle_id, started_at=now, active=True
            )
            vehicle.driver_id = driver_id
            session.add(assignment)
            session.commit()
            assignment_id = assignment.id

        # A fresh worker engine must respect the persisted cooldown, not process memory.
        restarted_engine = create_engine(url)
        try:
            restarted = sync.sync_once(
                restarted_engine,
                webfleet,
                client_factory=FakeClient,
                now=now + timedelta(seconds=30),
                sync_interval_seconds=60,
            )
            assert restarted == "rate_limited"
            assert provider_reads == ["vehicles", "objects"]
        finally:
            restarted_engine.dispose()

        # Start and stop two independent API lifespans on the same synthetic database.
        for _ in range(2):
            app = create_app(_test_settings(), engine=create_engine(url))
            with TestClient(app) as client:
                assert client.get("/api/health/ready").status_code == 200
                with app.state.sessions() as session:
                    state = session.get(SyncState, source)
                    assert state is not None and state.last_success_at is not None
                    vehicle = session.get(Vehicle, vehicle_id)
                    assert vehicle is not None and vehicle.license_plate == "GD 10601"
                    assert vehicle.driver_id == driver_id
                    assert session.get(Driver, driver_id) is not None
                    persisted = session.get(DriverAssignment, assignment_id)
                    assert persisted is not None and persisted.active
                    assert persisted.driver_id == driver_id
                    assert persisted.vehicle_id == vehicle_id
        assert provider_reads == ["vehicles", "objects"]
    finally:
        with Session(engine) as session:
            session.query(DriverAssignment).filter(DriverAssignment.driver_id == driver_id).delete()
            veh_ids = select(Vehicle.id).where(Vehicle.source_account == source)
            session.query(Measurement).filter(Measurement.vehicle_id.in_(veh_ids)).delete(
                synchronize_session=False
            )
            session.query(SyncState).filter(SyncState.source_account == source).delete()
            session.query(Vehicle).filter(Vehicle.source_account == source).delete()
            session.query(Driver).filter(Driver.id == driver_id).delete()
            session.commit()
        engine.dispose()


def test_idle_worker_without_webfleet_still_evaluates_deadlines(tmp_path, monkeypatch):
    """Review of #290: run_worker with sync_enabled=False creates and escalates deadline
    cases on its own, without anyone opening the alert centre."""
    from datetime import date

    from app.core.models import Base
    from app.modules.analytics.deadlines import warsaw_today
    from app.modules.analytics.models import DeadlineCase

    engine = create_engine(f"sqlite:///{tmp_path / 'idle.sqlite'}")
    Base.metadata.create_all(engine)
    settings = _test_settings(sync_enabled=False)
    today = warsaw_today(datetime.now(UTC))
    with Session(engine) as session:
        session.add(
            Vehicle(
                source_account=sync.account_key(settings.webfleet_account),
                external_uid="idle-deadline",
                name="Auto bez WEBFLEET",
                inspection_due_on=today + timedelta(days=3),
                insurance_due_on=date(today.year + 2, 1, 1),
            )
        )
        session.commit()
    code = asyncio.run(
        worker_cli.run_worker(
            settings=settings, engine=engine, heartbeat_path=tmp_path / "hb", once=True
        )
    )
    assert code == 0
    with Session(engine) as session:
        cases = session.scalars(select(DeadlineCase)).all()
        # Only the near inspection date has a case; the far insurance date has none.
        assert [(case.kind, case.state) for case in cases] == [("inspection", "open")]
        assert cases[0].notified_severity == "urgent"
    healthy, mode = worker_cli.check_worker_health(tmp_path / "hb", max_age_seconds=180)
    assert healthy is True and mode == "idle"

    # A failing evaluation is logged on its own logger and the idle worker keeps going.
    def broken(*_args, **_kwargs):
        raise RuntimeError("synthetic")

    import app.modules.analytics.deadlines as deadlines_module

    monkeypatch.setattr(deadlines_module, "evaluate_deadlines_once", broken)
    assert (
        asyncio.run(
            worker_cli.run_worker(
                settings=settings, engine=engine, heartbeat_path=tmp_path / "hb", once=True
            )
        )
        == 0
    )
