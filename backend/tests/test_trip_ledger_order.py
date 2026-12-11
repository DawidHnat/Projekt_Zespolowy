"""SCRUM-72: persistent ledger order per vehicle-month and continuity warnings."""

from datetime import UTC, datetime
from uuid import UUID, uuid4

from sqlalchemy import select

from app.core.models import Vehicle
from app.modules.audit.models import AuditEvent
from app.modules.fleet.sync import account_key
from app.modules.trips.models import Trip, TripAnnotation, TripLedgerOrder

ORIGIN = {"Origin": "http://127.0.0.1:5173"}
LEDGER = "/api/v1/trips/ledger"
ORDER = "/api/v1/trips/ledger/order"
MONTH = "2026-11"


def seed(app):
    """Car: three November trips in a continuous chain and one on 31.10 (previous month)."""
    source = account_key(app.state.settings.webfleet_account)
    with app.state.sessions() as session:
        car = Vehicle(source_account=source, external_uid="ord-car", name="Auto A")
        other = Vehicle(source_account=source, external_uid="ord-other", name="Auto B")
        session.add_all([car, other])
        session.flush()

        def trip(uid, vehicle, day, hour, start, end, minutes=30):
            return Trip(
                vehicle_id=vehicle.id,
                external_uid=uid,
                start_at=datetime(2026, 11 if day > 0 else 10, abs(day), hour, 0, tzinfo=UTC),
                end_at=datetime(2026, 11 if day > 0 else 10, abs(day), hour, minutes, tzinfo=UTC),
                start_address=start,
                end_address=end,
            )

        trips = [
            trip("o-1", car, 3, 7, "Baza", "Klient, ul. Długa 1"),
            trip("o-2", car, 3, 9, "klient ul długa 1", "Magazyn"),
            trip("o-3", car, 4, 7, "Magazyn", "Baza"),
            trip("o-x", other, 3, 8, "Inne", "Miejsce"),
            # 30.10 is October in Warsaw too: the previous month's last entry.
            trip("o-0", car, -30, 7, "Dom", "Gdzieś"),
        ]
        session.add_all(trips)
        session.commit()
        return {
            "car": str(car.id),
            "other": str(other.id),
            "trips": [str(item.id) for item in trips],
        }


def ledger(client, **params):
    response = client.get(LEDGER, params={"month": MONTH, **params})
    assert response.status_code == 200, response.text
    return response.json()


def ids(data):
    return [item["id"] for item in data["items"]]


def test_order_starts_chronological_and_moves_persist_across_pages(logged_in):
    app, client = logged_in
    seeded = seed(app)
    first, second, third = seeded["trips"][:3]
    data = ledger(client, vehicle_id=seeded["car"])
    assert ids(data) == [first, second, third]
    assert data["order"] == {"vehicle_id": seeded["car"], "version": 0}

    # Normalised places and a time gap: the chain is continuous.
    by_id = {item["id"]: item for item in data["items"]}
    assert by_id[second]["continuity"]["state"] == "ok"
    # The first November entry is compared with the last October one (different place).
    assert by_id[first]["continuity"]["state"] == "warning"
    assert "Dom" not in by_id[first]["continuity"]["warnings"][0]

    moved = client.post(
        ORDER,
        headers=ORIGIN,
        json={
            "vehicle_id": seeded["car"],
            "month": MONTH,
            "version": 0,
            "trip_id": third,
            "target_id": first,
            "place": "before",
        },
    )
    assert moved.status_code == 200, moved.text
    assert moved.json()["version"] == 1
    data = ledger(client, vehicle_id=seeded["car"])
    assert ids(data) == [third, first, second]
    # Order against time is a warning on the entry that follows the moved one.
    assert next(i for i in data["items"] if i["id"] == first)["continuity"]["state"] == "warning"
    # Paged and filtered reads keep the saved order.
    assert ids(ledger(client, vehicle_id=seeded["car"], page_size=1, page=2)) == [first]
    assert ids(ledger(client, vehicle_id=seeded["car"], q="magazyn")) == [third, second]
    # The other vehicle and the time/distance of the trips are untouched.
    assert ids(ledger(client, vehicle_id=seeded["other"])) == [seeded["trips"][3]]
    with app.state.sessions() as session:
        assert session.get(Trip, UUID(third)).start_at.day == 4

    # Keyboard steps skip nothing visible and stop at the edge.
    down = client.post(
        ORDER,
        headers=ORIGIN,
        json={
            "vehicle_id": seeded["car"],
            "month": MONTH,
            "version": 1,
            "trip_id": third,
            "step": 1,
        },
    )
    assert down.status_code == 200 and ids(ledger(client, vehicle_id=seeded["car"]))[:2] == [
        first,
        third,
    ]
    edge = client.post(
        ORDER,
        headers=ORIGIN,
        json={
            "vehicle_id": seeded["car"],
            "month": MONTH,
            "version": 2,
            "trip_id": first,
            "step": -1,
        },
    )
    assert edge.status_code == 409 and edge.json()["error"]["code"] == "STATE_UNCHANGED"
    with app.state.sessions() as session:
        assert (
            session.scalars(
                select(AuditEvent.operation).where(AuditEvent.operation == "trip.entry_reordered")
            ).all()
            == ["trip.entry_reordered"] * 2
        )


def test_parallel_moves_conflict_and_new_or_excluded_entries_keep_their_place(logged_in):
    app, client = logged_in
    seeded = seed(app)
    first, second, third = seeded["trips"][:3]
    body = {"vehicle_id": seeded["car"], "month": MONTH, "version": 0}
    assert (
        client.post(ORDER, headers=ORIGIN, json={**body, "trip_id": first, "step": 1}).status_code
        == 200
    )
    stale = client.post(ORDER, headers=ORIGIN, json={**body, "trip_id": third, "step": -1})
    assert stale.status_code == 409 and stale.json()["error"]["code"] == "VERSION_CONFLICT"
    assert ids(ledger(client, vehicle_id=seeded["car"])) == [second, first, third]

    # An excluded entry keeps its slot and is skipped as a neighbour.
    excluded = client.post(
        f"/api/v1/trips/{first}/exclude", headers=ORIGIN, json={"version": 1, "reason": "Prywatny"}
    )
    assert excluded.status_code == 200
    data = ledger(client, vehicle_id=seeded["car"])
    assert ids(data) == [second, third]
    assert data["items"][1]["continuity"]["previous_id"] == second
    blocked = client.post(
        ORDER, headers=ORIGIN, json={**body, "version": 1, "trip_id": first, "step": 1}
    )
    assert blocked.status_code == 409 and blocked.json()["error"]["code"] == "ENTRY_EXCLUDED"
    client.post(f"/api/v1/trips/{first}/restore", headers=ORIGIN, json={"version": 2})
    assert ids(ledger(client, vehicle_id=seeded["car"])) == [second, first, third]

    # A new manual entry lands chronologically; a missing place is unknown, not a warning.
    manual = client.post(
        "/api/v1/trips/manual",
        headers=ORIGIN,
        json={"vehicle_id": seeded["car"], "day": "2026-11-03", "start_time": "11:00"},
    ).json()
    data = ledger(client, vehicle_id=seeded["car"])
    assert ids(data) == [second, first, manual["id"], third]
    assert data["items"][2]["continuity"]["state"] == "unknown"
    # Moving it to another month drops it here and places it there.
    moved = client.patch(
        f"/api/v1/trips/{manual['id']}/entry",
        headers=ORIGIN,
        json={"version": manual["version"], "day": "2026-12-01"},
    )
    assert moved.status_code == 200
    assert ids(ledger(client, vehicle_id=seeded["car"])) == [second, first, third]
    assert ids(ledger(client, vehicle_id=seeded["car"], month="2026-12")) == [manual["id"]]


def test_order_validation_and_the_all_vehicles_view(logged_in):
    app, client = logged_in
    seeded = seed(app)
    first, _, third = seeded["trips"][:3]
    base = {"vehicle_id": seeded["car"], "month": MONTH, "version": 0, "trip_id": first}
    assert client.post(ORDER, headers=ORIGIN, json=base).status_code == 422
    assert (
        client.post(ORDER, headers=ORIGIN, json={**base, "step": 1, "target_id": third}).status_code
        == 422
    )
    foreign = client.post(ORDER, headers=ORIGIN, json={**base, "target_id": seeded["trips"][3]})
    assert foreign.status_code == 409
    assert client.post(ORDER, json={**base, "step": 1}).status_code in (401, 403)
    # All vehicles: grouped by vehicle name, each in its own order; no order version.
    data = ledger(client)
    assert data["order"] is None
    assert ids(data) == [*seeded["trips"][:3], seeded["trips"][3]]
    with app.state.sessions() as session:
        assert session.scalar(select(TripLedgerOrder)) is None
        assert session.scalar(select(TripAnnotation)) is None


def test_review_version_comes_from_the_same_read_as_the_order(logged_in, monkeypatch):
    """Review of #306: a save by another session during GET cannot pair old items/new version."""
    from app.modules.trips import order as order_module

    app, client = logged_in
    seeded = seed(app)
    first, second, third = seeded["trips"][:3]
    original = order_module.month_rows
    calls = {"count": 0}

    def interleaved(*args, **kwargs):
        if calls["count"] == 0:
            # Another session saves B, A, C (version 1) while this GET is running.
            with app.state.sessions() as other:
                other.add(
                    TripLedgerOrder(
                        vehicle_id=UUID(seeded["car"]),
                        month=MONTH,
                        trip_ids=[second, first, third],
                        version=1,
                        updated_at=datetime.now(UTC),
                    )
                )
                other.commit()
        calls["count"] += 1
        return original(*args, **kwargs)

    monkeypatch.setattr(order_module, "month_rows", interleaved)
    data = ledger(client, vehicle_id=seeded["car"])
    monkeypatch.setattr(order_module, "month_rows", original)
    # The listed order and its version belong together (both from before the save)...
    assert ids(data) == [first, second, third] and data["order"]["version"] == 0
    # ...so a move from this view is refused instead of acting on a hidden order.
    stale = client.post(
        ORDER,
        headers=ORIGIN,
        json={
            "vehicle_id": seeded["car"],
            "month": MONTH,
            "version": 0,
            "trip_id": third,
            "step": -1,
        },
    )
    assert stale.status_code == 409 and stale.json()["error"]["code"] == "VERSION_CONFLICT"
    fresh = ledger(client, vehicle_id=seeded["car"])
    assert ids(fresh) == [second, first, third] and fresh["order"]["version"] == 1


def test_review_missing_start_time_is_unknown_and_edges_follow_the_full_order(logged_in):
    """Review of #306: no start time is never midnight; search keeps both move directions."""
    app, client = logged_in
    seeded = seed(app)
    other = seeded["other"]

    def manual(**fields):
        response = client.post(
            "/api/v1/trips/manual",
            headers=ORIGIN,
            json={"vehicle_id": other, "day": "2026-11-20", **fields},
        )
        assert response.status_code == 201, response.text
        return response.json()

    timed = manual(start_time="09:00", end_time="09:30", start_label="A", end_label="B")
    untimed = manual(end_time="10:30", start_label="B", end_label="C")
    midnight = manual(start_time="00:00", end_time="00:10", start_label="X", end_label="Y")
    assert untimed["start_time_known"] is False and midnight["start_time_known"] is True
    # Chronologically the untimed entry sits at its 00:00 placeholder; put it after A->B.
    data = ledger(client, vehicle_id=other)
    moved = client.post(
        ORDER,
        headers=ORIGIN,
        json={
            "vehicle_id": other,
            "month": MONTH,
            "version": data["order"]["version"],
            "trip_id": untimed["id"],
            "target_id": timed["id"],
            "place": "after",
        },
    )
    assert moved.status_code == 200, moved.text
    data = ledger(client, vehicle_id=other)
    after = next(item for item in data["items"] if item["id"] == untimed["id"])
    assert after["continuity"]["previous_id"] == timed["id"]
    assert after["continuity"]["state"] == "unknown" and after["continuity"]["warnings"] == []
    # Editing other fields keeps the start time unknown.
    edited = client.patch(
        f"/api/v1/trips/{untimed['id']}/entry",
        headers=ORIGIN,
        json={"version": untimed["version"], "purpose": "Dostawa"},
    ).json()
    assert edited["start_time_known"] is False

    # Edges come from the full active order: a single search hit in the middle can move both ways.
    full = ids(ledger(client, vehicle_id=other))
    middle = full[1]
    label = next(i for i in data["items"] if i["id"] == middle)["start_label"]
    hit = ledger(client, vehicle_id=other, q=label)
    item = next(i for i in hit["items"] if i["id"] == middle)
    assert item["movable"] == {"up": True, "down": True}
    top = next(i for i in ledger(client, vehicle_id=other)["items"] if i["id"] == full[0])
    assert top["movable"] == {"up": False, "down": True}
    assert ledger(client, vehicle_id=other, sort="newest")["items"][0]["movable"] is None


def test_postgres_downgrade_refuses_to_drop_mileage_log_data():
    """Review of #296: rolling back 0024/0023 never deletes manual entries or the order."""
    import os
    import subprocess
    import sys

    import pytest
    from sqlalchemy import create_engine, inspect
    from sqlalchemy.engine import make_url
    from sqlalchemy.orm import Session

    url = os.environ.get("TEST_DATABASE_URL")
    if not url:
        pytest.skip("Requires an isolated PostgreSQL database")
    parsed = make_url(url)
    assert parsed.host in ("127.0.0.1", "localhost")
    assert parsed.database.startswith("fleet_flow_test")

    def migrate(*args):
        return subprocess.run(
            [sys.executable, "-m", "alembic", *args],
            env={**os.environ, "DATABASE_URL": url, "SYNC_ENABLED": "false"},
            capture_output=True,
            text=True,
        )

    assert migrate("upgrade", "head").returncode == 0
    engine = create_engine(url)
    source = account_key(f"ledger-pg-{uuid4().hex}")
    try:
        with Session(engine) as session:
            car = Vehicle(source_account=source, external_uid="ledger-pg", name="Ewidencja PG")
            session.add(car)
            session.flush()
            session.add(
                Trip(
                    vehicle_id=car.id,
                    external_uid=f"manual:{uuid4()}",
                    origin="manual",
                    start_at=datetime(2026, 11, 3, 7, 0, tzinfo=UTC),
                )
            )
            session.commit()
            car_id = car.id
        blocked = migrate("downgrade", "0025_merge_trip_file_fuel_photos")
        assert blocked.returncode != 0
        assert "SCRUM-71" in (blocked.stderr + blocked.stdout)
        # The whole downgrade ran in one transaction: nothing of 0024 was dropped either.
        assert "start_time_known" in {c["name"] for c in inspect(engine).get_columns("trips")}
        with Session(engine) as session:
            assert session.scalar(select(Trip).where(Trip.vehicle_id == car_id)) is not None
    finally:
        with Session(engine) as session:
            for trip in session.scalars(
                select(Trip).join(Vehicle).where(Vehicle.source_account == source)
            ):
                session.delete(trip)
            for vehicle in session.scalars(select(Vehicle).where(Vehicle.source_account == source)):
                session.delete(vehicle)
            session.commit()
        engine.dispose()
