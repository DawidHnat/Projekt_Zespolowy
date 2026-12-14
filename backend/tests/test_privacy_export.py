"""SCRUM-110: subject data export isolation across two drivers, manifest, and no secrets."""

import json
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from app.core.models import Driver, Vehicle
from app.modules.auth.models import User
from app.modules.drivers.models import DriverAssignment
from app.modules.fleet.sync import account_key
from app.modules.trips.models import Trip, TripAnnotation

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
        d1 = Driver(
            source_account=source,
            display_name="Anna Pierwsza",
            first_name="Anna",
            last_name="Pierwsza",
            active=True,
        )
        d2 = Driver(
            source_account=source,
            display_name="Piotr Drugi",
            first_name="Piotr",
            last_name="Drugi",
            active=True,
        )
        d_foreign = Driver(
            source_account=account_key("other-source"),
            display_name="Obcy Kierowca",
            first_name="Obcy",
            last_name="Kierowca",
            active=True,
        )
        session.add_all([vehicle, d1, d2, d_foreign])
        session.flush()
        session.add_all(
            [
                DriverAssignment(
                    driver_id=d1.id,
                    vehicle_id=vehicle.id,
                    started_at=t0,
                    ended_at=None,
                    active=True,
                ),
                DriverAssignment(
                    driver_id=d1.id,
                    vehicle_id=vehicle.id,
                    started_at=t0 - timedelta(days=60),
                    ended_at=t0 - timedelta(days=30),
                    active=False,
                ),
                DriverAssignment(
                    driver_id=d2.id,
                    vehicle_id=vehicle.id,
                    started_at=t0 - timedelta(days=5),
                    ended_at=t0 - timedelta(days=1),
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
        d_foreign_id = str(d_foreign.id)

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

    # Foreign-source driver must not be disclosed
    foreign_res = client.post(
        "/api/v1/privacy/export",
        headers=ORIGIN,
        json={
            "subject_type": "driver",
            "subject_id": d_foreign_id,
            "approved_reference": "SCRUM-113-REQ-FOREIGN",
        },
    )
    assert foreign_res.status_code == 404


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


def test_driver_export_separates_source_and_annotation_drivers_and_validates_reference(logged_in):
    """SCRUM-204: source driver and annotation driver data stay strictly separated."""
    app, client = logged_in
    source = account_key(app.state.settings.webfleet_account)
    other_source = account_key("foreign-export-source")
    t0 = datetime(2026, 11, 15, 9, 0, tzinfo=UTC)

    with app.state.sessions() as session:
        actor_id = session.query(User.id).first()[0]
        vehicle = Vehicle(
            source_account=source,
            external_uid="exp204-v1",
            name="Auto 204",
            license_plate="GD 20401",
            active=True,
        )
        foreign_vehicle = Vehicle(
            source_account=other_source,
            external_uid="exp204-foreign",
            name="Auto Obce",
            license_plate="WA 99999",
            active=True,
        )
        driver_a = Driver(
            source_account=source,
            display_name="Kierowca Zrodlowy",
            first_name="Kierowca",
            last_name="Zrodlowy",
            active=True,
        )
        driver_b = Driver(
            source_account=source,
            display_name="Kierowca Adnotacji",
            first_name="Kierowca",
            last_name="Adnotacji",
            active=True,
        )
        driver_c = Driver(
            source_account=source,
            display_name="Tylko Adnotacja",
            first_name="Tylko",
            last_name="Adnotacja",
            active=True,
        )
        session.add_all([vehicle, foreign_vehicle, driver_a, driver_b, driver_c])
        session.flush()

        # Trip 1: source driver A, annotation explicitly assigned to driver B.
        trip_split = Trip(
            vehicle_id=vehicle.id,
            external_uid="exp204-split",
            start_at=t0,
            end_at=t0 + timedelta(minutes=20),
            distance_km=Decimal("15.500"),
            driver_id=driver_a.id,
        )
        # Trip 2: no source driver, annotation assigned to driver C only.
        trip_ann_only = Trip(
            vehicle_id=vehicle.id,
            external_uid="exp204-ann-only",
            start_at=t0 + timedelta(hours=1),
            end_at=t0 + timedelta(hours=1, minutes=20),
            distance_km=Decimal("9.250"),
            driver_id=None,
        )
        # Trip 3: source driver A, annotation has no separate driver_id (belongs to source driver).
        trip_same = Trip(
            vehicle_id=vehicle.id,
            external_uid="exp204-same",
            start_at=t0 + timedelta(hours=2),
            end_at=t0 + timedelta(hours=2, minutes=15),
            distance_km=Decimal("5.000"),
            driver_id=driver_a.id,
        )
        # Trip 4: foreign source vehicle annotated with driver B must stay isolated.
        trip_foreign = Trip(
            vehicle_id=foreign_vehicle.id,
            external_uid="exp204-foreign-trip",
            start_at=t0 + timedelta(hours=3),
            end_at=t0 + timedelta(hours=3, minutes=10),
            distance_km=Decimal("4.000"),
            driver_id=None,
        )
        session.add_all([trip_split, trip_ann_only, trip_same, trip_foreign])
        session.flush()
        session.add_all(
            [
                TripAnnotation(
                    trip_id=trip_split.id,
                    driver_id=driver_b.id,
                    purpose="Cel prywatny B",
                    description="Opis tylko dla B",
                    version=2,
                    updated_by=actor_id,
                    updated_at=t0,
                ),
                TripAnnotation(
                    trip_id=trip_ann_only.id,
                    driver_id=driver_c.id,
                    purpose="Cel tylko C",
                    description="Opis tylko C",
                    version=2,
                    updated_by=actor_id,
                    updated_at=t0,
                ),
                TripAnnotation(
                    trip_id=trip_same.id,
                    driver_id=None,
                    purpose="Cel wspolny A",
                    description="Opis zrodlowy A",
                    version=2,
                    updated_by=actor_id,
                    updated_at=t0,
                ),
                TripAnnotation(
                    trip_id=trip_foreign.id,
                    driver_id=driver_b.id,
                    purpose="Obce zrodlo",
                    description="Nie wolno wyeksportowac",
                    version=2,
                    updated_by=actor_id,
                    updated_at=t0,
                ),
            ]
        )
        session.commit()
        a_id, b_id, c_id = str(driver_a.id), str(driver_b.id), str(driver_c.id)
        split_id = str(trip_split.id)

    # Whitespace-only approved_reference must be rejected.
    bad_ref = client.post(
        "/api/v1/privacy/export",
        headers=ORIGIN,
        json={"subject_type": "driver", "subject_id": a_id, "approved_reference": "   "},
    )
    assert bad_ref.status_code == 422

    # Driver A: gets trip_split as source_driver WITHOUT driver B's annotation,
    # and trip_same WITH its own annotation.
    res_a = client.post(
        "/api/v1/privacy/export",
        headers=ORIGIN,
        json={"subject_type": "driver", "subject_id": a_id, "approved_reference": " SCRUM-204-A "},
    )
    assert res_a.status_code == 200
    body_a = res_a.json()
    assert body_a["manifest"]["approved_reference"] == "SCRUM-204-A"
    by_id_a = {t["id"]: t for t in body_a["data"]["trips"]}
    assert len(by_id_a) == 2
    assert by_id_a[split_id]["driver_role"] == "source_driver"
    assert by_id_a[split_id]["purpose"] is None
    assert by_id_a[split_id]["description"] is None
    assert "Cel prywatny B" not in json.dumps(body_a)
    assert "Cel wspolny A" in json.dumps(body_a)

    # Driver B: gets trip_split as annotation_driver WITH driver B's annotation,
    # and NEVER gets foreign_vehicle's trip.
    res_b = client.post(
        "/api/v1/privacy/export",
        headers=ORIGIN,
        json={"subject_type": "driver", "subject_id": b_id, "approved_reference": "SCRUM-204-B"},
    )
    assert res_b.status_code == 200
    trips_b = res_b.json()["data"]["trips"]
    assert len(trips_b) == 1
    assert trips_b[0]["id"] == split_id
    assert trips_b[0]["driver_role"] == "annotation_driver"
    assert trips_b[0]["purpose"] == "Cel prywatny B"
    assert trips_b[0]["description"] == "Opis tylko dla B"
    assert "Obce zrodlo" not in json.dumps(res_b.json())

    # Driver C: present ONLY in TripAnnotation still receives their annotated trip.
    res_c = client.post(
        "/api/v1/privacy/export",
        headers=ORIGIN,
        json={"subject_type": "driver", "subject_id": c_id, "approved_reference": "SCRUM-204-C"},
    )
    assert res_c.status_code == 200
    trips_c = res_c.json()["data"]["trips"]
    assert len(trips_c) == 1
    assert trips_c[0]["driver_role"] == "annotation_driver"
    assert trips_c[0]["purpose"] == "Cel tylko C"
