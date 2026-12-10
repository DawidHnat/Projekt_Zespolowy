"""SCRUM-71: monthly mileage log, manual entries, corrections and exclusions."""

from datetime import UTC, date, datetime
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import select

from app.core.models import Driver, Vehicle
from app.modules.audit.models import AuditEvent
from app.modules.drivers.models import DriverCategory
from app.modules.fleet.sync import account_key
from app.modules.trips.importer import reconcile_day
from app.modules.trips.models import Trip, TripAnnotation
from app.modules.trips.service import polish_day

ORIGIN = {"Origin": "http://127.0.0.1:5173"}
LEDGER = "/api/v1/trips/ledger"
MONTH = "2026-11"


def seed(app):
    source = account_key(app.state.settings.webfleet_account)
    with app.state.sessions() as session:
        car = Vehicle(
            source_account=source, external_uid="syn-car", name="Auto A", license_plate="SYN 1"
        )
        bus = Vehicle(
            source_account=source,
            external_uid="syn-bus",
            name="Autobus B",
            license_plate="SYN 2",
            gross_weight_kg=12000,
        )
        driver = Driver(source_account=source, display_name="Jan Testowy", active=True)
        session.add_all([car, bus, driver])
        session.flush()
        session.add(DriverCategory(driver_id=driver.id, category="B"))
        trips = [
            Trip(
                vehicle_id=car.id,
                external_uid="wf-1",
                start_at=datetime(2026, 11, 2, 7, 0, tzinfo=UTC),
                end_at=datetime(2026, 11, 2, 8, 0, tzinfo=UTC),
                distance_km=Decimal("12.5"),
                start_address="Gdańsk",
                end_address="Sopot",
                driver_id=driver.id,
            ),
            Trip(
                vehicle_id=car.id,
                external_uid="wf-2",
                start_at=datetime(2026, 11, 3, 7, 0, tzinfo=UTC),
                distance_km=None,
                start_address="Sopot",
                end_address="Gdynia",
            ),
            # 23:30 UTC on 31.10 is already 1.11 in Warsaw (UTC+1): it belongs to November.
            Trip(
                vehicle_id=car.id,
                external_uid="wf-0",
                start_at=datetime(2026, 10, 31, 23, 30, tzinfo=UTC),
                distance_km=Decimal("3"),
            ),
        ]
        session.add_all(trips)
        session.commit()
        return {
            "car": str(car.id),
            "bus": str(bus.id),
            "driver": str(driver.id),
            "trips": [str(trip.id) for trip in trips],
        }


def ledger(client, **params):
    response = client.get(LEDGER, params={"month": MONTH, **params})
    assert response.status_code == 200, response.text
    return response.json()


def test_month_tiles_cover_complete_entries_and_named_gaps(logged_in):
    app, client = logged_in
    ids = seed(app)
    data = ledger(client)
    # The 31.10 23:30 UTC trip is the first of November in Warsaw: counted once, here.
    assert data["total"] == 3
    first = next(item for item in data["items"] if item["id"] == ids["trips"][0])
    assert first["missing"] == ["purpose"] and first["complete"] is False
    assert first["driver"]["display_name"] == "Jan Testowy"
    second = next(item for item in data["items"] if item["id"] == ids["trips"][1])
    assert second["missing"] == ["driver", "purpose", "distance"]
    assert data["summary"]["trips"] == 3
    assert data["summary"]["complete_km"] == 0
    assert data["summary"]["missing_purpose"] == 3
    assert data["summary"]["missing_distance"] == 1
    patch = client.patch(
        f"/api/v1/trips/{ids['trips'][0]}/annotation",
        headers=ORIGIN,
        json={"purpose": "Serwis", "version": 1},
    )
    assert patch.status_code == 200
    data = ledger(client)
    assert data["summary"]["complete_km"] == 12.5
    assert ledger(client, sort="longest")["items"][0]["id"] == ids["trips"][0]
    assert [i["id"] for i in ledger(client, sort="newest")["items"]][0] == ids["trips"][1]
    assert ledger(client, q="gdyn")["total"] == 1
    assert ledger(client, vehicle_id=ids["bus"])["total"] == 0
    assert client.get(LEDGER, params={"month": "2026-13"}).status_code == 422


def test_manual_entry_is_local_versioned_and_survives_reimport(logged_in):
    app, client = logged_in
    ids = seed(app)
    created = client.post(
        "/api/v1/trips/manual",
        headers=ORIGIN,
        json={
            "vehicle_id": ids["car"],
            "day": "2026-11-14",
            "start_time": "08:15",
            "end_time": "09:00",
            "start_label": "Biuro",
            "end_label": "Klient",
            "distance_km": "20.5",
            "driver_id": ids["driver"],
            "purpose": "Spotkanie",
        },
    )
    assert created.status_code == 201, created.text
    entry = created.json()
    assert entry["origin"] == "manual" and entry["complete"] is True
    assert entry["day"] == "2026-11-14" and entry["source"] is None
    # Saturday entry, incomplete fields are allowed and named.
    partial = client.post(
        "/api/v1/trips/manual", headers=ORIGIN, json={"vehicle_id": ids["car"], "day": "2026-11-15"}
    )
    assert partial.status_code == 201
    assert partial.json()["missing"] == ["driver", "purpose", "distance"]
    assert ledger(client)["summary"]["complete_km"] == 20.5

    moved = client.patch(
        f"/api/v1/trips/{entry['id']}/entry",
        headers=ORIGIN,
        json={"version": entry["version"], "day": "2026-12-01", "distance_km": "21"},
    )
    assert moved.status_code == 200, moved.text
    assert ledger(client)["summary"]["complete_km"] == 0
    assert ledger(client, month="2026-12")["summary"]["complete_km"] == 21
    stale = client.patch(
        f"/api/v1/trips/{entry['id']}/entry",
        headers=ORIGIN,
        json={"version": entry["version"], "purpose": "Stary szkic"},
    )
    assert stale.status_code == 409 and stale.json()["error"]["code"] == "VERSION_CONFLICT"

    # A completed WEBFLEET day that lists nothing never withdraws the manual entry.
    with app.state.sessions() as session:
        car = session.get(Vehicle, UUID(ids["car"]))
        start, end = polish_day(date(2026, 12, 1))
        reconcile_day(session, car, start, end, set(), set(), datetime.now(UTC))
        session.commit()
        assert session.get(Trip, UUID(entry["id"])).withdrawn_at is None
    assert ledger(client, month="2026-12")["total"] == 1
    # Usage analytics stay WEBFLEET history.
    usage = client.get(
        "/api/v1/analytics/usage",
        params={"from_day": "2026-12-01", "through": "2026-12-01", "vehicle_ids": ids["car"]},
    ).json()
    # No WEBFLEET report for that day: "no data", and the manual entry is not counted.
    assert usage["items"][0]["trip_count"] in (None, 0)


def test_webfleet_corrections_keep_the_raw_trip_and_respect_driver_rules(logged_in):
    app, client = logged_in
    ids = seed(app)
    trip_id = ids["trips"][1]
    corrected = client.patch(
        f"/api/v1/trips/{trip_id}/entry",
        headers=ORIGIN,
        json={"version": 1, "end_label": "Gdynia Port", "distance_km": "9.75"},
    )
    assert corrected.status_code == 200, corrected.text
    body = corrected.json()
    assert body["corrected"] is True and body["end_label"] == "Gdynia Port"
    assert body["source"] == {
        "start_address": "Sopot",
        "end_address": "Gdynia",
        "distance_km": None,
    }
    with app.state.sessions() as session:
        raw = session.get(Trip, UUID(trip_id))
        assert raw.end_address == "Gdynia" and raw.distance_km is None
    read_only = client.patch(
        f"/api/v1/trips/{trip_id}/entry",
        headers=ORIGIN,
        json={"version": body["version"], "day": "2026-11-20"},
    )
    assert read_only.status_code == 422
    assert read_only.json()["error"]["code"] == "SOURCE_FIELD_READ_ONLY"
    cleared = client.patch(
        f"/api/v1/trips/{trip_id}/entry",
        headers=ORIGIN,
        json={"version": body["version"], "end_label": None},
    )
    assert cleared.json()["end_label"] == "Gdynia" and cleared.json()["corrected"] is True
    # SCRUM-70: a category-B driver cannot be chosen for the 12 t bus.
    bus_entry = client.post(
        "/api/v1/trips/manual", headers=ORIGIN, json={"vehicle_id": ids["bus"], "day": "2026-11-05"}
    ).json()
    blocked = client.patch(
        f"/api/v1/trips/{bus_entry['id']}/entry",
        headers=ORIGIN,
        json={"version": bus_entry["version"], "driver_id": ids["driver"]},
    )
    assert blocked.status_code == 409 and blocked.json()["error"]["code"] == "LICENSE_INCOMPATIBLE"
    with app.state.sessions() as session:
        operations = session.scalars(
            select(AuditEvent.operation).where(AuditEvent.entity_type == "trip_annotation")
        ).all()
        assert "trip.manual_created" in operations and "trip.entry_updated" in operations


def test_exclusion_keeps_the_trace_and_reimport_does_not_restore_it(logged_in):
    app, client = logged_in
    ids = seed(app)
    trip_id = ids["trips"][0]
    no_reason = client.post(f"/api/v1/trips/{trip_id}/exclude", headers=ORIGIN, json={"version": 1})
    assert no_reason.status_code == 422
    excluded = client.post(
        f"/api/v1/trips/{trip_id}/exclude",
        headers=ORIGIN,
        json={"version": 1, "reason": "Przejazd prywatny"},
    )
    assert excluded.status_code == 200
    assert excluded.json()["excluded"]["reason"] == "Przejazd prywatny"
    data = ledger(client)
    assert data["total"] == 2 and data["summary"]["excluded"] == 1
    assert ledger(client, excluded=True)["items"][0]["id"] == trip_id
    edit = client.patch(
        f"/api/v1/trips/{trip_id}/entry", headers=ORIGIN, json={"version": 2, "purpose": "x"}
    )
    assert edit.status_code == 409 and edit.json()["error"]["code"] == "ENTRY_EXCLUDED"
    # The same WEBFLEET record comes back in a re-import: the exclusion stays.
    with app.state.sessions() as session:
        trip = session.get(Trip, UUID(trip_id))
        trip.withdrawn_at = None
        session.commit()
        assert session.get(TripAnnotation, UUID(trip_id)).excluded_at is not None
    assert ledger(client)["summary"]["excluded"] == 1
    # The SCRUM-62 period view does not count it either.
    mileage = client.get(
        "/api/v1/trips/mileage",
        params={"vehicle_id": ids["car"], "from_day": "2026-11-01", "through": "2026-11-30"},
    ).json()
    assert mileage["total"] == 2
    restored = client.post(f"/api/v1/trips/{trip_id}/restore", headers=ORIGIN, json={"version": 2})
    assert restored.status_code == 200 and restored.json()["excluded"] is None
    assert ledger(client)["total"] == 3


def test_review_period_view_uses_corrections_month_bounds_and_lock_order(logged_in, monkeypatch):
    """Review of #296: one effective value in both views, 422 at year edges, fixed lock order."""
    from app.modules.trips import ledger as ledger_module

    app, client = logged_in
    ids = seed(app)
    trip_id = ids["trips"][0]
    corrected = client.patch(
        f"/api/v1/trips/{trip_id}/entry",
        headers=ORIGIN,
        json={"version": 1, "distance_km": "99", "start_label": "Gdańsk Port"},
    )
    assert corrected.status_code == 200, corrected.text
    period = client.get(
        "/api/v1/trips/mileage",
        params={"vehicle_id": ids["car"], "from_day": "2026-11-01", "through": "2026-11-30"},
    ).json()
    row = next(item for item in period["items"] if item["id"] == trip_id)
    assert row["distance_km"] == 99 and row["start_address"] == "Gdańsk Port"
    # 99 corrected + 3 raw; the trip without a distance stays unknown.
    assert period["summary"]["known_km"] == 102
    monthly = next(i for i in ledger(client)["items"] if i["id"] == trip_id)
    assert monthly["distance_km"] == row["distance_km"]
    assert monthly["source"]["distance_km"] == 12.5
    # One entry by id, whatever the list filters (used to resolve a version conflict).
    single = client.get(f"/api/v1/trips/{trip_id}/entry").json()
    assert single["version"] == monthly["version"] and single["distance_km"] == 99
    assert client.get(f"/api/v1/trips/{uuid4()}/entry").status_code == 404

    for month in ("0000-01", "9999-12", "1999-12", "3000-01"):
        response = client.get(LEDGER, params={"month": month})
        assert response.status_code == 422, month

    # Moving a manual entry locks both vehicles in UUID order, whatever the direction.
    entry = client.post(
        "/api/v1/trips/manual", headers=ORIGIN, json={"vehicle_id": ids["bus"], "day": "2026-11-06"}
    ).json()
    locked: list[str] = []
    original = ledger_module._vehicle

    def spy(session, source, vehicle_id, *, lock=False):
        if lock:
            locked.append(str(vehicle_id))
        return original(session, source, vehicle_id, lock=lock)

    monkeypatch.setattr(ledger_module, "_vehicle", spy)
    moved = client.patch(
        f"/api/v1/trips/{entry['id']}/entry",
        headers=ORIGIN,
        json={"version": entry["version"], "vehicle_id": ids["car"]},
    )
    assert moved.status_code == 200, moved.text
    assert locked == sorted([ids["bus"], ids["car"]], key=UUID)
