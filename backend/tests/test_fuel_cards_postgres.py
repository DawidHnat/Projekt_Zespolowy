import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, func, inspect, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from app.core.models import Vehicle
from app.core.settings import Settings
from app.main import create_app
from app.modules.auth.models import User
from app.modules.auth.service import password_hasher
from app.modules.fleet.sync import account_key
from app.modules.fuel_cards.models import CardAssignment, FuelCard

ORIGIN = {"Origin": "http://127.0.0.1:5173"}


@pytest.fixture
def fuel_database():
    url = os.environ.get("TEST_DATABASE_URL")
    if not url:
        pytest.skip("Requires an isolated PostgreSQL database")
    parsed = make_url(url)
    assert parsed.host in ("127.0.0.1", "localhost")
    assert parsed.database.startswith("fleet_flow_test")
    schema = "fuel_test_" + uuid4().hex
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


def test_fuel_migration_concurrent_create_version_conflict_restart_and_rollback(fuel_database):
    url = fuel_database
    env = {**os.environ, "DATABASE_URL": url, "SYNC_ENABLED": "false"}

    def migration(command, target):
        return subprocess.run(
            [sys.executable, "-m", "alembic", command, target],
            env=env,
            capture_output=True,
            text=True,
        )

    engine = create_engine(url)
    assert migration("upgrade", "head").returncode == 0
    assert migration("downgrade", "0020_merge_oil_audit_full_card").returncode == 0
    assert not inspect(engine).has_table("fuel_cards")
    assert migration("upgrade", "head").returncode == 0
    suffix = uuid4().hex
    account = "fuel-" + suffix
    with Session(engine) as session:
        car = Vehicle(
            source_account=account_key(account), external_uid=suffix, name="Synthetic fuel vehicle"
        )
        session.add_all(
            [
                car,
                User(
                    username=suffix,
                    display_name="Synthetic fuel administrator",
                    role="admin",
                    password_hash=password_hasher.hash("synthetic-fuel-password"),
                ),
            ]
        )
        session.commit()
        vehicle = str(car.id)
    settings = Settings(
        database_url=url, webfleet_account=account, fuel_pin_keys=(Fernet.generate_key().decode(),)
    )
    payload = {
        "request_id": str(uuid4()),
        "identifier": suffix,
        "operator": "MOL",
        "last_four": "0012",
        "vehicle_id": vehicle,
    }

    def call(method, path, body):
        with TestClient(create_app(settings)) as client:
            assert (
                client.post(
                    "/api/v1/auth/login",
                    headers=ORIGIN,
                    json={"username": suffix, "password": "synthetic-fuel-password"},
                ).status_code
                == 200
            )
            response = client.request(method, path, headers=ORIGIN, json=body)
            return response.status_code, response.json()

    base = "/api/v1/fuel-cards"
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: call("POST", base, payload), range(2)))
    assert results[0] == results[1] and results[0][0] == 201
    identity = results[0][1]["id"]
    with Session(engine) as session:
        assert session.scalar(select(func.count()).select_from(CardAssignment)) == 1
    update = {**payload, "version": 1, "vehicle_id": None, "status": "blocked"}
    requests = [{**update, "request_id": str(uuid4())} for _ in range(2)]
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda body: call("PUT", f"{base}/{identity}", body), requests))
    assert sorted(result[0] for result in results) == [200, 409]
    assert call("POST", base, payload)[0] == 201
    rollback = migration("downgrade", "0020_merge_oil_audit_full_card")
    assert rollback.returncode != 0 and "keep the additive schema" in rollback.stderr
    with Session(engine) as session:
        assert session.scalar(select(func.count()).select_from(FuelCard)) == 1
    engine.dispose()
