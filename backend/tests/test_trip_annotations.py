import json
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.engine import make_url

from app.core.models import Driver, Vehicle
from app.core.settings import Settings
from app.main import create_app
from app.modules.auth.models import User
from app.modules.auth.service import aware, current_user
from app.modules.drivers.compatibility import HISTORICAL_ASSIGNMENT_WARNING
from app.modules.fleet.sync import account_key
from app.modules.trips.models import Trip, TripAnnotation

ORIGIN = {"Origin": "http://127.0.0.1:5173"}
START = datetime(2026, 1, 10, 10, tzinfo=UTC)


def add_trip(session, source, *, vehicle=None, start=START, end=START + timedelta(hours=1)):
    if vehicle is None:
        vehicle = Vehicle(source_account=source, external_uid=uuid4().hex, name="Pojazd testowy")
        session.add(vehicle)
        session.flush()
    trip = Trip(
        vehicle_id=vehicle.id,
        external_uid=uuid4().hex,
        start_at=start,
        end_at=end,
        distance_km=Decimal("12.345"),
    )
    session.add(trip)
    session.flush()
    return vehicle, trip


@pytest.fixture
def stored_trip(logged_in):
    app, client = logged_in
    with app.state.sessions() as session:
        vehicle, trip = add_trip(session, account_key(app.state.settings.webfleet_account))
        ids = str(vehicle.id), str(trip.id)
        session.commit()
    return app, client, *ids


def patch(client, trip_id, **fields):
    return client.patch(
        f"/api/v1/trips/{trip_id}/annotation",
        headers={**ORIGIN, "Content-Type": "application/json"},
        content=json.dumps(fields),
    )


def test_mileage_period_sums_without_pagination_and_tracks_missing_purpose(logged_in):
    app, client = logged_in
    with app.state.sessions() as session:
        vehicle, trip = add_trip(session, account_key(app.state.settings.webfleet_account))
        second = Trip(
            vehicle_id=vehicle.id,
            external_uid=uuid4().hex,
            start_at=START + timedelta(hours=2),
            end_at=START + timedelta(hours=3),
            distance_km=Decimal("7.655"),
        )
        session.add(second)
        # Unknown distance and a withdrawn trip are not part of the known-km sum.
        session.add(
            Trip(
                vehicle_id=vehicle.id,
                external_uid=uuid4().hex,
                start_at=START + timedelta(hours=4),
                end_at=None,
                distance_km=None,
            )
        )
        session.add(
            Trip(
                vehicle_id=vehicle.id,
                external_uid=uuid4().hex,
                start_at=START + timedelta(hours=5),
                end_at=START + timedelta(hours=6),
                distance_km=Decimal("100"),
                withdrawn_at=datetime.now(UTC),
            )
        )
        session.flush()
        session.add(
            TripAnnotation(
                trip_id=trip.id,
                purpose="Serwis",
                version=2,
                updated_by=session.scalar(select(User).limit(1)).id,
                updated_at=datetime.now(UTC),
            )
        )
        session.commit()
        vehicle_id = str(vehicle.id)

    response = client.get(
        "/api/v1/trips/mileage",
        params={
            "vehicle_id": vehicle_id,
            "from_day": "2026-01-10",
            "through": "2026-01-10",
            "page": 1,
            "page_size": 1,
        },
    )
    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 3
    assert len(body["items"]) == 1
    assert body["summary"] == {"known_km": 20.0, "missing_purpose": 2, "missing_distance": 1}
    assert "documented_km" not in body["summary"]
    assert body["coverage"]["state"] == "unavailable"
    assert body["coverage"]["requested_days"] == 1


def test_annotation_is_durable_audited_and_separate_from_source(stored_trip):
    app, client, vehicle_id, trip_id = stored_trip
    original = client.get(f"/api/v1/trips/{trip_id}").json()
    assert original["annotation"] == {
        "purpose": None,
        "description": None,
        "driver_id": None,
        "driver": None,
        "version": 1,
        "updated_at": None,
        "updated_by": None,
    }
    saved = patch(
        client, trip_id, version=1, purpose="  Odbiór testowy  ", description="Opis\nDrugi wiersz"
    )
    assert saved.status_code == 200
    note = saved.json()
    assert note["purpose"] == "Odbiór testowy" and note["version"] == 2
    assert note["updated_by"]["display_name"] == "Osoba testowa"
    assert datetime.fromisoformat(note["updated_at"]).tzinfo is not None
    after = client.get(f"/api/v1/trips/{trip_id}").json()
    assert {k: v for k, v in after.items() if k != "annotation"} == {
        k: v for k, v in original.items() if k != "annotation"
    }
    # Re-importing source facts updates the same Trip; local annotations are untouched.
    with app.state.sessions() as session:
        trip = session.get(Trip, UUID(trip_id))
        trip.distance_km = Decimal("15.000")
        trip.end_at = START + timedelta(hours=2)
        session.commit()
    reimported = client.get(f"/api/v1/trips/{trip_id}").json()
    assert reimported["annotation"] == note
    assert reimported["distance_km"] == 15 and reimported["duration_seconds"] == 7200
    with app.state.sessions() as session:
        persisted = session.get(TripAnnotation, UUID(trip_id))
        assert persisted.description == "Opis\nDrugi wiersz" and persisted.version == 2
    assert after["vehicle_id"] == vehicle_id and "external_uid" not in after


def test_partial_patch_clear_and_optimistic_conflict(stored_trip):
    _, client, _, trip_id = stored_trip
    first = patch(client, trip_id, version=1, purpose="Cel", description="Opis").json()
    conflict = patch(client, trip_id, version=1, purpose="Spóźniona zmiana")
    assert conflict.status_code == 409 and conflict.json()["error"]["code"] == "VERSION_CONFLICT"
    assert client.get(f"/api/v1/trips/{trip_id}").json()["annotation"] == first
    second = patch(client, trip_id, version=2, purpose=None).json()
    assert second["purpose"] is None and second["description"] == "Opis" and second["version"] == 3
    third = patch(client, trip_id, version=3, description=" \n ").json()
    assert third["description"] is None and third["version"] == 4


def test_history_and_mileage_preserve_source_facts_and_manual_driver(stored_trip):
    app, client, vehicle_id, trip_id = stored_trip
    with app.state.sessions() as session:
        source = account_key(app.state.settings.webfleet_account)
        imported = Driver(source_account=source, display_name="Kierowca z historii")
        manual = Driver(source_account=source, display_name="Kierowca wskazany ręcznie")
        session.add_all([imported, manual])
        session.flush()
        trip = session.get(Trip, UUID(trip_id))
        trip.driver_id = imported.id
        trip.start_address = "Początek testowy"
        trip.end_address = "Koniec testowy"
        session.add(
            TripAnnotation(
                trip_id=trip.id,
                driver_id=manual.id,
                purpose="Odbiór",
                version=2,
                updated_by=session.scalar(select(User)).id,
                updated_at=START,
            )
        )
        imported_id, manual_id = str(imported.id), str(manual.id)
        session.commit()

    detail = client.get(f"/api/v1/trips/{trip_id}")
    history = client.get(
        "/api/v1/trips",
        params={
            "vehicle_id": vehicle_id,
            "from": START.isoformat(),
            "to": (START + timedelta(hours=2)).isoformat(),
        },
    )
    mileage = client.get(
        "/api/v1/trips/mileage",
        params={"vehicle_id": vehicle_id, "from_day": "2026-01-10", "through": "2026-01-10"},
    )
    assert [response.status_code for response in (detail, history, mileage)] == [200, 200, 200]
    for payload in (detail.json(), history.json()["items"][0], mileage.json()["items"][0]):
        assert payload["vehicle_name"] == "Pojazd testowy"
        assert payload["start_address"] == "Początek testowy"
        assert payload["end_address"] == "Koniec testowy"
        assert payload["driver_id"] == imported_id
        annotation = payload["annotation"]
        assert annotation["driver_id"] == manual_id
        assert annotation["driver"]["display_name"] == "Kierowca wskazany ręcznie"
        assert annotation["driver"]["historical_warning"] == HISTORICAL_ASSIGNMENT_WARNING


@pytest.mark.parametrize(
    "fields",
    [
        {},
        {"version": 1},
        {"version": True, "purpose": "Cel"},
        {"version": "1", "purpose": "Cel"},
        {"version": 1.5, "purpose": "Cel"},
        {"version": 0, "purpose": "Cel"},
        {"version": 1, "purpose": "x" * 201},
        {"version": 1, "description": "x" * 2001},
        {"version": 1, "purpose": "a\nb"},
        {"version": 1, "description": "a\x00b"},
        {"version": 1, "description": "a\ud800b"},
        {"version": 1, "purpose": False},
        {"version": 1, "distance_km": 0},
        {"version": 1, "updated_by": str(uuid4()), "purpose": "Cel"},
    ],
)
def test_invalid_patch_does_not_write_or_reflect_input(stored_trip, fields):
    _, client, _, trip_id = stored_trip
    assert patch(client, trip_id, **fields).status_code == 422
    assert client.get(f"/api/v1/trips/{trip_id}").json()["annotation"]["version"] == 1


def test_authentication_origin_roles_and_account_isolation(stored_trip):
    app, client, vehicle_id, trip_id = stored_trip
    path = f"/api/v1/trips/{trip_id}/annotation"
    assert client.patch(path, json={"version": 1, "purpose": "Cel"}).status_code == 403
    assert (
        client.patch(
            path, headers={"Origin": "https://other.example"}, json={"version": 1, "purpose": "Cel"}
        ).status_code
        == 403
    )
    with app.state.sessions() as session:
        _, foreign = add_trip(session, "different-source")
        foreign_id = str(foreign.id)
        user = session.scalar(select(User))
        user.role = "viewer"
        session.commit()
    assert client.get(f"/api/v1/trips/{trip_id}").status_code == 200
    assert patch(client, trip_id, version=1, purpose="Cel").status_code == 403
    assert client.get(f"/api/v1/trips/{foreign_id}").status_code == 404
    with app.state.sessions() as session:
        session.scalar(select(User)).role = "editor"
        session.commit()
    assert patch(client, foreign_id, version=1, purpose="Cel").status_code == 404
    assert patch(client, str(uuid4()), version=1, purpose="Cel").status_code == 404
    assert patch(client, trip_id, version=1, purpose="Cel").status_code == 200
    client.post("/api/v1/auth/logout", headers=ORIGIN)
    assert client.get(f"/api/v1/trips/{trip_id}").status_code == 401
    assert (
        client.get(
            "/api/v1/trips",
            params={
                "vehicle_id": vehicle_id,
                "from": START.isoformat(),
                "to": (START + timedelta(days=1)).isoformat(),
            },
        ).status_code
        == 401
    )
    assert patch(client, trip_id, version=2, purpose="Cel").status_code == 401


def test_trip_list_ranges_pagination_and_unknown_values(stored_trip):
    app, client, vehicle_id, trip_id = stored_trip
    with app.state.sessions() as session:
        vehicle = session.get(Vehicle, UUID(vehicle_id))
        _, before = add_trip(
            session,
            vehicle.source_account,
            vehicle=vehicle,
            start=START - timedelta(hours=1),
            end=START,
        )
        _, overlap = add_trip(
            session,
            vehicle.source_account,
            vehicle=vehicle,
            start=START - timedelta(hours=1),
            end=START + timedelta(minutes=1),
        )
        _, point = add_trip(session, vehicle.source_account, vehicle=vehicle, start=START, end=None)
        point.distance_km = None
        _, zero = add_trip(session, vehicle.source_account, vehicle=vehicle, start=START, end=START)
        _, after = add_trip(
            session,
            vehicle.source_account,
            vehicle=vehicle,
            start=START + timedelta(days=1),
            end=None,
        )
        included = {trip_id, str(overlap.id), str(point.id), str(zero.id)}
        excluded = {str(before.id), str(after.id)}
        session.commit()
    params = {
        "vehicle_id": vehicle_id,
        "from": START.isoformat(),
        "to": (START + timedelta(days=1)).isoformat(),
        "page_size": 2,
    }
    first = client.get("/api/v1/trips", params=params).json()
    second = client.get("/api/v1/trips", params={**params, "page": 2}).json()
    items = first["items"] + second["items"]
    assert first["total"] == second["total"] == 4
    assert {item["id"] for item in items} == included
    assert not ({item["id"] for item in items} & excluded)
    assert any(item["distance_km"] is None and item["end_at"] is None for item in items)
    assert all(item["geometry"] is None for item in items)
    assert (
        client.get("/api/v1/trips", params={**params, "from": "2026-01-10T00:00:00"}).status_code
        == 422
    )
    assert (
        client.get("/api/v1/trips", params={**params, "to": START.isoformat()}).status_code == 422
    )
    assert (
        client.get(
            "/api/v1/trips", params={**params, "to": (START + timedelta(days=94)).isoformat()}
        ).status_code
        == 422
    )
    assert client.get("/api/v1/trips", params={**params, "page_size": 101}).status_code == 422
    assert client.get("/api/v1/trips", params={**params, "page": 10**100}).status_code == 422
    assert client.get("/api/v1/trips", params={**params, "page": 100_001}).status_code == 422
    assert (
        client.get(
            "/api/v1/trips",
            params={
                **params,
                "from": "0001-01-01T00:00:00+01:00",
                "to": "0001-01-02T00:00:00+01:00",
            },
        ).status_code
        == 422
    )
    assert (
        client.get("/api/v1/trips", params={**params, "vehicle_id": str(uuid4())}).status_code
        == 404
    )


@pytest.mark.parametrize("initial_version", [1, 2])
def test_postgres_two_editors_cannot_silently_overwrite_each_other(initial_version):
    url = os.environ.get("TEST_DATABASE_URL")
    if not url:
        pytest.skip("Requires an isolated PostgreSQL test database")
    assert make_url(url).database.startswith("fleet_flow_test"), "Refusing a non-test database"
    migration = subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        env={**os.environ, "DATABASE_URL": url, "SYNC_ENABLED": "false"},
        capture_output=True,
        text=True,
    )
    assert migration.returncode == 0, "Failed to initialize the isolated test schema"
    app = create_app(Settings(url, webfleet_account=uuid4().hex))
    with app.state.sessions() as session:
        user = User(
            username=uuid4().hex,
            display_name="Test",
            role="editor",
            password_hash="unused-synthetic",
        )
        session.add(user)
        _, trip = add_trip(session, account_key(app.state.settings.webfleet_account))
        session.flush()
        trip_id, user_id = str(trip.id), user.id
        if initial_version == 2:
            session.add(
                TripAnnotation(
                    trip_id=trip.id,
                    purpose="Pierwsza",
                    version=2,
                    updated_by=user.id,
                    updated_at=START,
                )
            )
        session.commit()

    def authenticated_test_user():
        with app.state.sessions() as session:
            return session.get(User, user_id)

    app.dependency_overrides[current_user] = authenticated_test_user
    with TestClient(app) as client:

        def write(index):
            return patch(
                client, trip_id, version=initial_version, purpose=f"Edytor {index}"
            ).status_code

        with ThreadPoolExecutor(max_workers=2) as pool:
            assert sorted(pool.map(write, range(2))) == [200, 409]
        with app.state.sessions() as session:
            annotation = session.get(TripAnnotation, UUID(trip_id))
            assert annotation.version == initial_version + 1
            assert annotation.purpose in {"Edytor 0", "Edytor 1"}
            assert aware(annotation.updated_at) > START


def test_latest_trips_selects_before_pagination_and_keeps_corrections(logged_in):
    app, client = logged_in
    source = account_key(app.state.settings.webfleet_account)
    with app.state.sessions() as session:
        user = session.scalar(select(User))
        car, first = add_trip(session, source)
        car.license_plate = "TEST01"
        _, tied = add_trip(session, source, vehicle=car)
        winner = min(first.id, tied.id)
        session.add(
            TripAnnotation(
                trip_id=winner,
                version=2,
                updated_by=user.id,
                updated_at=START,
                start_label="Magazyn",
                distance_km=Decimal("3.500"),
            )
        )
        for i in [1, 2]:
            _, newer = add_trip(
                session, source, vehicle=car, start=START + timedelta(days=i), end=None
            )
            if i == 1:
                newer.withdrawn_at = START
            else:
                session.add(
                    TripAnnotation(
                        trip_id=newer.id,
                        excluded_at=START,
                        version=2,
                        updated_by=user.id,
                        updated_at=START,
                    )
                )
        _, old = add_trip(session, source, start=START - timedelta(days=500), end=None)
        old.start_time_known = False
        old.distance_km = None
        add_trip(session, "other")
        inactive, _ = add_trip(session, source)
        inactive.active = False
        archived, _ = add_trip(session, source)
        archived.archived = True
        archived.archived_at = START
        session.add(Vehicle(source_account=source, external_uid=uuid4().hex, name="Bez tras"))
        old_id = str(old.id)
        session.commit()
    path = "/api/v1/trips/latest"
    first_page = client.get(path, params={"page_size": 1}).json()
    assert first_page["total"] == 2
    (latest,) = first_page["items"]
    assert latest["id"] == str(winner)
    assert latest["license_plate"] == "TEST01"
    assert latest["start_address"] == "Magazyn"
    assert latest["distance_km"] == 3.5
    (second,) = client.get(path, params={"page": 2, "page_size": 1}).json()["items"]
    assert second["id"] == old_id
    assert second["start_time_known"] is False
    assert second["distance_km"] is None
    assert client.get(path, params={"page": 3, "page_size": 1}).json()["items"] == []
    assert client.get(path, params={"page_size": 101}).status_code == 422


def test_latest_trips_require_session(application):
    _, client = application
    assert client.get("/api/v1/trips/latest").status_code == 401
