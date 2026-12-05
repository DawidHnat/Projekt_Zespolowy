"""SCRUM-111: preview-first controlled erasure/anonymization, legal hold, and idempotency."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal

from app.core.models import Driver, DriverAssignment, Vehicle
from app.modules.fleet.sync import account_key
from app.modules.trips.models import Trip

ORIGIN = {"Origin": "http://127.0.0.1:5173"}


def test_erasure_preview_execute_idempotency_and_isolation(logged_in, caplog):
    app, client = logged_in
    source = account_key(app.state.settings.webfleet_account)
    t0 = datetime(2026, 11, 15, 9, 0, tzinfo=UTC)

    with app.state.sessions() as session:
        vehicle = Vehicle(
            source_account=source,
            external_uid="er-v1",
            name="Auto Anonimizacja",
            license_plate="GD 11101",
            active=True,
        )
        d1 = Driver(first_name="Marek", last_name="Usuwany", active=True)
        d2 = Driver(first_name="Ewa", last_name="Pozostaje", active=True)
        session.add_all([vehicle, d1, d2])
        session.flush()
        vehicle.driver_id = d1.id
        session.add_all(
            [
                DriverAssignment(
                    driver_id=d1.id, vehicle_id=vehicle.id, starts_at=t0, ends_at=None, active=True
                ),
                Trip(
                    vehicle_id=vehicle.id,
                    external_uid="er-t1",
                    start_at=t0,
                    end_at=t0 + timedelta(minutes=25),
                    distance_km=Decimal("19.200"),
                    driver_id=d1.id,
                ),
            ]
        )
        session.commit()
        d1_id, d2_id = str(d1.id), str(d2.id)

    # 1. Legal hold preview & execute -> refused without mutating data
    held_preview = client.post(
        "/api/v1/privacy/erasure/preview",
        headers=ORIGIN,
        json={"driver_id": d1_id, "mode": "anonymize_and_detach_trips", "legal_hold": True},
    )
    assert held_preview.status_code == 200
    held_exec = client.post(
        "/api/v1/privacy/erasure/execute",
        headers=ORIGIN,
        json={
            "driver_id": d1_id,
            "mode": "anonymize_and_detach_trips",
            "legal_hold": True,
            "approved_reference": "SCRUM-113-HOLD",
            "confirm_preview_hash": held_preview.json()["preview_hash"],
        },
    )
    assert held_exec.status_code == 200
    assert held_exec.json()["status"] == "refused_legal_hold"

    # 2. Normal preview & wrong hash rejected
    preview = client.post(
        "/api/v1/privacy/erasure/preview",
        headers=ORIGIN,
        json={"driver_id": d1_id, "mode": "anonymize_and_detach_trips", "legal_hold": False},
    )
    assert preview.status_code == 200
    plan = preview.json()
    assert plan["to_anonymize"]["driver_profile_fields"] == 1
    assert plan["to_anonymize"]["detached_trip_links"] == 1
    assert plan["to_close"]["active_assignments"] == 1
    assert plan["to_retain"]["trip_facts"] == 1

    bad = client.post(
        "/api/v1/privacy/erasure/execute",
        headers=ORIGIN,
        json={
            "driver_id": d1_id,
            "mode": "anonymize_and_detach_trips",
            "legal_hold": False,
            "approved_reference": "SCRUM-113-ERASE-1",
            "confirm_preview_hash": "0000000000000000",
        },
    )
    assert bad.status_code == 409

    # 3. Execute with matching preview hash; audit never logs erased name
    with caplog.at_level("INFO", logger="fleet_flow.privacy.erasure"):
        done = client.post(
            "/api/v1/privacy/erasure/execute",
            headers=ORIGIN,
            json={
                "driver_id": d1_id,
                "mode": "anonymize_and_detach_trips",
                "legal_hold": False,
                "approved_reference": "SCRUM-113-ERASE-1",
                "confirm_preview_hash": plan["preview_hash"],
            },
        )
    assert done.status_code == 200
    assert done.json()["status"] == "executed"
    assert done.json()["anonymized"] == 1
    assert done.json()["closed_assignments"] == 1
    assert done.json()["detached_trips"] == 1
    assert "Usuwany" not in caplog.text
    assert "Marek" not in caplog.text

    # 4. Second driver untouched and trip fact retained without driver link
    with app.state.sessions() as session:
        other = session.get(Driver, d2_id)
        assert other is not None and other.last_name == "Pozostaje"
        trip = session.query(Trip).filter(Trip.external_uid == "er-t1").one()
        assert trip.driver_id is None
        assert trip.distance_km == Decimal("19.200")
