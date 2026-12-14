from datetime import date, timedelta
from decimal import Decimal
from uuid import UUID

from app.core.models import Vehicle
from app.modules.fleet.sync import account_key
from app.modules.trips.models import Trip, TripHistoryDay
from app.modules.trips.service import polish_day

ORIGIN = {"Origin": "http://127.0.0.1:5173"}
DRIVERS = "/api/v1/drivers"
TRIPS = "/api/v1/trips"


def test_reassignment_preserves_historical_driver_and_annotation(logged_in):
    app, client = logged_in
    day = date(2026, 11, 12)
    start, end = polish_day(day)
    source = account_key(app.state.settings.webfleet_account)
    with app.state.sessions() as session:
        car = Vehicle(source_account=source, external_uid="qa-history-car", name="QA car")
        session.add(car)
        session.commit()
        car_id = str(car.id)

    def create_driver(name):
        response = client.post(
            DRIVERS,
            headers=ORIGIN,
            json={
                "phone": "+48 435 322 245",
                "first_name": name,
                "last_name": "Synthetic",
                "identifier": f"qa-{name}",
            },
        )
        assert response.status_code == 201
        return response.json()

    first = create_driver("First")
    second = create_driver("Second")

    def assign(driver):
        response = client.post(
            f"{DRIVERS}/{driver['id']}/assignments",
            headers=ORIGIN,
            json={"version": driver["version"], "vehicle_id": car_id},
        )
        assert response.status_code == 201
        return response.json()

    initial = assign(first)
    with app.state.sessions() as session:
        trip = Trip(
            vehicle_id=UUID(car_id),
            external_uid="qa-historical-trip",
            driver_id=UUID(first["id"]),
            start_at=start + timedelta(hours=8),
            end_at=start + timedelta(hours=9),
            distance_km=Decimal("12.345"),
        )
        session.add_all(
            [trip, TripHistoryDay(vehicle_id=UUID(car_id), report_day=day, imported_at=end)]
        )
        session.commit()
        trip_id = str(trip.id)

    annotation = client.patch(
        f"{TRIPS}/{trip_id}/annotation",
        headers=ORIGIN,
        json={"version": 1, "purpose": "Serwis", "description": "Syntetyczny opis"},
    )
    assert annotation.status_code == 200
    params = {"vehicle_id": car_id, "from_day": day.isoformat(), "through": day.isoformat()}
    before = client.get(f"{TRIPS}/mileage", params=params)
    assert before.status_code == 200
    assert before.json()["summary"] == {
        "known_km": 12.345,
        "missing_purpose": 0,
        "missing_distance": 0,
    }
    assert before.json()["items"][0]["driver_id"] == first["id"]

    closed = client.patch(
        f"{DRIVERS}/{first['id']}/assignments/{initial['assignment']['id']}/close",
        headers=ORIGIN,
        json={"version": initial["driver_version"]},
    )
    assert closed.status_code == 200
    assert closed.json()["assignment"]["active"] is False
    assign(second)

    with app.state.sessions() as session:
        assert session.get(Vehicle, UUID(car_id)).driver_id == UUID(second["id"])

    detail = client.get(f"{TRIPS}/{trip_id}")
    assert detail.status_code == 200
    assert detail.json()["id"] == trip_id
    assert detail.json()["driver_id"] == first["id"]
    assert detail.json()["distance_km"] == 12.345
    assert detail.json()["annotation"] == annotation.json()
    history = client.get(
        TRIPS,
        params={"vehicle_id": car_id, "from": start.isoformat(), "to": end.isoformat()},
    )
    assert history.status_code == 200
    assert history.json()["items"] == [detail.json()]
    after = client.get(f"{TRIPS}/mileage", params=params)
    assert after.status_code == 200
    assert after.json() == before.json()
