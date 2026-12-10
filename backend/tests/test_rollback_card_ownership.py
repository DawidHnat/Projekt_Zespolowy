"""SCRUM-169: protect manual vehicle card edits written by pre-0011 backends during rollback."""

from __future__ import annotations

import os
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, select, text
from sqlalchemy.orm import Session

from app.core.config import WebfleetSettings
from app.core.models import Measurement, SyncState, Vehicle
from app.modules.fleet import sync

BACKEND_DIR = Path(__file__).resolve().parents[1]


def test_postgres_rollback_legacy_patch_preserves_manual_fields_across_sync():
    """Simulate C15: legacy backend updates card fields without manual_* flags, then sync runs."""
    url = os.environ.get("TEST_DATABASE_URL", "")
    if not url.startswith("postgresql+psycopg://"):
        pytest.skip("PostgreSQL TEST_DATABASE_URL required for SCRUM-169 trigger test")

    env = {**os.environ, "DATABASE_URL": url}
    up = subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=BACKEND_DIR,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert up.returncode == 0, up.stderr or up.stdout

    raw_account = f"scrum169-{uuid4().hex[:8]}"
    source = sync.account_key(raw_account)
    uid = f"wf-169-{uuid4().hex[:8]}"
    engine = create_engine(url)
    vehicle_id = None
    try:
        with Session(engine) as session:
            vehicle = Vehicle(
                source_account=source,
                external_uid=uid,
                name="WEBFLEET Original",
                license_plate="GD 00001",
                vehicle_type="dostawczy",
                active=True,
            )
            session.add(vehicle)
            session.commit()
            vehicle_id = vehicle.id

        # Simulate legacy backend (pre-0011) PATCH: updates name/plate and bumps card_version,
        # WITHOUT setting manual_name / manual_license_plate flags.
        with engine.begin() as conn:
            conn.execute(
                text(
                    "UPDATE vehicles "
                    "SET name = :name, license_plate = :plate, card_version = card_version + 1 "
                    "WHERE id = :vid"
                ),
                {"name": "Ręczna Nazwa Rollback", "plate": "GD 99169", "vid": vehicle_id},
            )

        with Session(engine) as session:
            after_legacy = session.get(Vehicle, vehicle_id)
            assert after_legacy is not None
            assert after_legacy.manual_name is True
            assert after_legacy.manual_license_plate is True
            assert after_legacy.manual_vehicle_type is False

        # Resume sync on newer backend: WEBFLEET sends old values, manual edits must survive,
        # while untouched vehicle_type is still updated from WEBFLEET.
        class FakeClient:
            def __init__(self, _settings):
                pass

            async def __aenter__(self):
                return self

            async def __aexit__(self, *_exc):
                return None

            async def fetch_vehicles(self):
                return [
                    {
                        "objectuid": uid,
                        "objectno": "169",
                        "objectname": "WEBFLEET Overwrite Attempt",
                        "licenseplatenumber": "GD 00001",
                        "vehicletype": "ciezarowy",
                    }
                ]

            async def fetch_objects(self):
                return []

        webfleet = WebfleetSettings(
            account=raw_account,
            username="synthetic",
            password="synthetic",
            api_key="synthetic",
        )
        result = sync.sync_once(
            engine,
            webfleet,
            client_factory=FakeClient,
            now=datetime(2026, 12, 10, 12, 0, tzinfo=UTC),
            sync_interval_seconds=60,
        )
        assert result == "ok"

        with Session(engine) as session:
            final = session.scalar(select(Vehicle).where(Vehicle.id == vehicle_id))
            assert final is not None
            assert final.name == "Ręczna Nazwa Rollback"
            assert final.license_plate == "GD 99169"
            assert final.vehicle_type == "ciezarowy"
    finally:
        with Session(engine) as session:
            if vehicle_id is not None:
                session.execute(
                    text("DELETE FROM audit_events WHERE vehicle_id = :vid"), {"vid": vehicle_id}
                )
                session.query(Measurement).filter(Measurement.vehicle_id == vehicle_id).delete()
                session.query(Vehicle).filter(Vehicle.id == vehicle_id).delete()
            session.query(SyncState).filter(SyncState.source_account == source).delete()
            session.commit()
        engine.dispose()
