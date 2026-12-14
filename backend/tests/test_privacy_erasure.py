"""SCRUM-111: preview-first controlled erasure/anonymization, legal hold, and idempotency."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import UUID

from app.core.models import Driver, Vehicle
from app.modules.drivers.models import DriverAssignment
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
        d1 = Driver(
            source_account=source,
            display_name="Marek Usuwany",
            first_name="Marek",
            last_name="Usuwany",
            identifier="EMP-111",
            active=True,
        )
        d2 = Driver(
            source_account=source,
            display_name="Ewa Pozostaje",
            first_name="Ewa",
            last_name="Pozostaje",
            active=True,
        )
        d_foreign = Driver(
            source_account=account_key("other-source"),
            display_name="Obcy Usuwany",
            first_name="Obcy",
            last_name="Usuwany",
            active=True,
        )
        session.add_all([vehicle, d1, d2, d_foreign])
        session.flush()
        vehicle.driver_id = d1.id
        session.add_all(
            [
                DriverAssignment(
                    driver_id=d1.id,
                    vehicle_id=vehicle.id,
                    started_at=t0,
                    ended_at=None,
                    active=True,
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
        d1_id, d2_id, d_foreign_id = str(d1.id), str(d2.id), str(d_foreign.id)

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

    # 4. Idempotent retry with the same preview hash returns 200 already_anonymized
    retry = client.post(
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
    assert retry.status_code == 200
    assert retry.json()["status"] == "already_anonymized"

    # 5. Foreign-source driver cannot be previewed or erased
    foreign = client.post(
        "/api/v1/privacy/erasure/preview",
        headers=ORIGIN,
        json={"driver_id": d_foreign_id, "mode": "anonymize", "legal_hold": False},
    )
    assert foreign.status_code == 404

    # 6. Anonymized driver has zero remaining PII, assignment ended_at persisted,
    #    second driver untouched and trip fact retained without driver link
    with app.state.sessions() as session:
        erased = session.get(Driver, UUID(d1_id))
        assert erased is not None
        assert erased.display_name == "Zanonimizowany Kierowca"
        assert erased.identifier is None
        assert "Marek" not in (erased.search_text or "")
        assert "Usuwany" not in (erased.search_text or "")
        assignment = (
            session.query(DriverAssignment).filter(DriverAssignment.driver_id == UUID(d1_id)).one()
        )
        assert assignment.active is False
        assert assignment.ended_at is not None

        other = session.get(Driver, UUID(d2_id))
        assert other is not None and other.last_name == "Pozostaje"
        trip = session.query(Trip).filter(Trip.external_uid == "er-t1").one()
        assert trip.driver_id is None
        assert trip.distance_km == Decimal("19.200")


def test_photo_changes_invalidate_approved_preview_and_idempotent_retry(logged_in):
    from app.modules.drivers.models import DriverPhoto

    app, client = logged_in
    source = account_key(app.state.settings.webfleet_account)
    with app.state.sessions() as session:
        driver = Driver(source_account=source, display_name="Synthetic Photo", photo_version=1)
        session.add(driver)
        session.flush()
        identity = driver.id
        session.add(
            DriverPhoto(
                driver_id=identity,
                content=b"synthetic",
                mime_type="image/png",
                updated_at=datetime.now(UTC),
            )
        )
        session.commit()
    payload = {"driver_id": str(identity)}

    def preview(**fields):
        response = client.post(
            "/api/v1/privacy/erasure/preview", headers=ORIGIN, json={**payload, **fields}
        )
        assert response.status_code == 200
        return response.json()

    def execute(plan, **fields):
        return client.post(
            "/api/v1/privacy/erasure/execute",
            headers=ORIGIN,
            json={
                **payload,
                "approved_reference": "SYNTHETIC-REVIEW",
                "confirm_preview_hash": plan["preview_hash"],
                **fields,
            },
        )

    first = preview()
    assert first["to_anonymize"]["driver_photos"] == 1
    with app.state.sessions() as session:
        session.get(Driver, identity).photo_version += 1
        session.get(DriverPhoto, identity).content = b"replacement"
        session.commit()
    assert execute(first).status_code == 409
    held = preview(legal_hold=True)
    assert held["to_anonymize"]["driver_photos"] == 0
    assert held["to_retain"]["driver_photos"] == 1
    assert execute(held, legal_hold=True).json()["status"] == "refused_legal_hold"
    with app.state.sessions() as session:
        assert session.get(DriverPhoto, identity).content == b"replacement"
    approved = preview()
    assert execute(approved).json()["deleted_photos"] == 1
    assert execute(approved).json()["deleted_photos"] == 0
    with app.state.sessions() as session:
        session.get(Driver, identity).photo_version += 1
        session.add(
            DriverPhoto(
                driver_id=identity,
                content=b"new after erasure",
                mime_type="image/png",
                updated_at=datetime.now(UTC),
            )
        )
        session.commit()
    assert execute(approved).status_code == 409
    with app.state.sessions() as session:
        assert session.get(DriverPhoto, identity).content == b"new after erasure"
    assert execute(preview()).json()["deleted_photos"] == 1
