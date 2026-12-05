"""SCRUM-110: subject data export isolation across two drivers, manifest, and no secrets."""

import json
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from app.core.models import Driver, DriverAssignment, Vehicle
from app.modules.auth.models import User
from app.modules.fleet.sync import account_key
from app.modules.trips.models import Trip

ORIGIN = {"Origin": "http://127.0.0.1:5173"}


def test_driver_export_isolates_two_people_on_same_vehicle_and_includes_manifest(logged_in, caplog):
    app, client = logged_in
    source = account_key(app.state.settings.webfleet_account)
    t0 = datetime(2026, 11, 10, 8, 0, tzinfo=UTC)

    with app.state.sessions() as session:
        vehicle = Vehicle(
            source_account=source,
            external_uid="exp-v1",
            name="Auto Wspólne",
            license_plate="GD 11001",
            active=True,
        )
        d1 = Driver(first_name="Anna", last_name="Pierwsza", active=True)
        d2 = Driver(first_name="Piotr", last_name="Drugi", active=True)
        session.add_all([vehicle, d1, d2])
        session.flush()
        session.add_all(
            [
                DriverAssignment(
                    driver_id=d1.id, vehicle_id=vehicle.id, starts_at=t0, ends_at=None, active=True
                ),
                DriverAssignment(
                    driver_id=d2.id,
                    vehicle_id=vehicle.id,
                    starts_at=t0 - timedelta(days=5),
                    ends_at=t0 - timedelta(days=1),
                    active=False,
                ),
                Trip(
                    vehicle_id=vehicle.id,
                    external_uid="exp-t1",
                    start_at=t0,
                    end_at=t0 + timedelta(minutes=30),
                    distance_km=Decimal("22.000"),
                    driver_id=d1.id,
                ),
                Trip(
                    vehicle_id=vehicle.id,
                    external_uid="exp-t2",
                    start_at=t0 - timedelta(days=2),
                    end_at=t0 - timedelta(days=2) + timedelta(minutes=30),
                    distance_km=Decimal("33.000"),
                    driver_id=d2.id,
                ),
            ]
        )
        session.commit()
        d1_id = str(d1.id)

    with caplog.at_level("INFO", logger="fleet_flow.privacy.export"):
        res = client.post(
            "/api/v1/privacy/export",
            headers=ORIGIN,
            json={
                "subject_type": "driver",
                "subject_id": d1_id,
                "approved_reference": "SCRUM-113-REQ-1",
                "from_at": (t0 - timedelta(days=10)).isoformat(),
                "to_at": (t0 + timedelta(days=1)).isoformat(),
            },
        )
    assert res.status_code == 200
    body = res.json()
    assert body["manifest"]["subject_id"] == d1_id
    assert body["manifest"]["approved_reference"] == "SCRUM-113-REQ-1"
    assert body["manifest"]["truncated"] is False
    assert body["data"]["driver"]["last_name"] == "Pierwsza"
    assert len(body["data"]["assignments"]) == 1
    assert len(body["data"]["trips"]) == 1
    assert body["data"]["trips"][0]["distance_km"] == 22.0
    # Strict isolation: second driver's name and trip never appear
    assert "Drugi" not in json.dumps(body)
    assert "Pierwsza" not in caplog.text


def test_user_export_never_exposes_password_hash(logged_in):
    app, client = logged_in
    with app.state.sessions() as session:
        user_id = str(session.query(User.id).first()[0])

    res = client.post(
        "/api/v1/privacy/export",
        headers=ORIGIN,
        json={
            "subject_type": "user",
            "subject_id": user_id,
            "approved_reference": "SCRUM-113-REQ-2",
        },
    )
    assert res.status_code == 200
    account = res.json()["data"]["account"]
    assert "password_hash" not in account
    assert account["username"] == "test-user"
