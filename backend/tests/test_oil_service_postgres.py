"""Synthetic PostgreSQL serialization, migration and restart evidence for SCRUM-189."""

import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from app.core.models import Vehicle
from app.core.settings import Settings
from app.main import create_app
from app.modules.auth.models import User
from app.modules.auth.service import password_hasher
from app.modules.fleet.sync import account_key
from app.modules.maintenance.models import OilChange


@pytest.fixture
def oil_database():
    url = os.environ.get("TEST_DATABASE_URL")
    if not url:
        pytest.skip("Requires an isolated PostgreSQL database")
    parsed = make_url(url)
    assert parsed.host in ("127.0.0.1", "localhost")
    assert parsed.database.startswith("fleet_flow_test")
    schema = "oil_test_" + uuid4().hex
    engine = create_engine(url)
    with engine.begin() as connection:
        connection.execute(text(f'CREATE SCHEMA "{schema}"'))
    try:
        yield parsed.update_query_dict({"options": f"-csearch_path={schema}"}).render_as_string(
            hide_password=False
        )
    finally:
        with engine.begin() as connection:
            connection.execute(text(f'DROP SCHEMA "{schema}" CASCADE'))
        engine.dispose()


def test_concurrent_retries_conflicts_restart_and_guarded_downgrade(oil_database):
    url = oil_database
    env = {**os.environ, "DATABASE_URL": url, "SYNC_ENABLED": "false"}

    def migration(target):
        command = "upgrade" if target == "head" else "downgrade"
        return subprocess.run(
            [sys.executable, "-m", "alembic", command, target],
            env=env,
            capture_output=True,
            text=True,
        )

    assert migration("head").returncode == 0
    assert migration("0016_trip_withdrawn").returncode == 0
    assert migration("head").returncode == 0
    suffix = uuid4().hex
    account = "synthetic-oil-" + suffix
    engine = create_engine(url)
    with Session(engine) as session:
        vehicle = Vehicle(
            source_account=account_key(account), external_uid=suffix, name="Synthetic oil"
        )
        user = User(
            username=suffix,
            display_name="Synthetic editor",
            role="editor",
            password_hash=password_hasher.hash("synthetic-oil-password"),
        )
        session.add_all([vehicle, user])
        session.commit()
        identity = str(vehicle.id)
    settings = Settings(database_url=url, webfleet_account=account)
    body = {
        "version": 0,
        "request_id": str(uuid4()),
        "performed_day": datetime.now(UTC).date().isoformat(),
        "odometer_km": 1000,
        "scope": "oil",
    }
    path = f"/api/v1/maintenance/oil/{identity}/changes"

    def write(payload):
        with TestClient(create_app(settings)) as client:
            assert (
                client.post(
                    "/api/v1/auth/login",
                    headers={"Origin": "http://127.0.0.1:5173"},
                    json={"username": suffix, "password": "synthetic-oil-password"},
                ).status_code
                == 200
            )
            response = client.post(path, headers={"Origin": "http://127.0.0.1:5173"}, json=payload)
            return response.status_code, response.json()

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(write, [body, body]))
    assert results == [(200, {"version": 1}), (200, {"version": 1})]
    assert write({**body, "request_id": str(uuid4())})[0] == 409
    assert write({**body, "odometer_km": 999})[0] == 409
    with Session(engine) as session:
        assert (
            len(session.scalars(select(OilChange).where(OilChange.vehicle_id == vehicle.id)).all())
            == 1
        )
    assert write(body) == (200, {"version": 1})
    rollback = migration("0016_trip_withdrawn")
    assert rollback.returncode != 0 and "keep the additive schema" in rollback.stderr
    with Session(engine) as session:
        assert (
            len(session.scalars(select(OilChange).where(OilChange.vehicle_id == vehicle.id)).all())
            == 1
        )
    engine.dispose()
