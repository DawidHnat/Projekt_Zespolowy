from datetime import date, timedelta
from decimal import Decimal

from app.core.models import Vehicle
from app.modules.fleet.sync import account_key
from app.modules.trips.models import Trip
from app.modules.trips.service import polish_day


def test_usage_deduplicates_selection_and_distinguishes_zero_from_missing(logged_in):
    app, client = logged_in
    day = date(2026, 11, 12)
    start, end = polish_day(day)
    source = account_key(app.state.settings.webfleet_account)
    with app.state.sessions() as session:
        zero, missing, measured = [
            Vehicle(source_account=source, external_uid=f"usage-{name}", name=name)
            for name in ("Zero", "Missing", "Measured")
        ]
        session.add_all([zero, missing, measured])
        session.flush()
        session.add_all(
            [
                Trip(
                    vehicle_id=zero.id,
                    external_uid="zero",
                    start_at=start,
                    distance_km=Decimal("0"),
                ),
                Trip(vehicle_id=missing.id, external_uid="missing", start_at=start),
                Trip(
                    vehicle_id=measured.id,
                    external_uid="measured-a",
                    start_at=start,
                    distance_km=Decimal("12.345"),
                ),
                Trip(
                    vehicle_id=measured.id,
                    external_uid="measured-b",
                    start_at=end - timedelta(seconds=1),
                    distance_km=Decimal("0.655"),
                ),
                Trip(
                    vehicle_id=measured.id,
                    external_uid="withdrawn",
                    start_at=start + timedelta(minutes=5),
                    distance_km=Decimal("70"),
                    withdrawn_at=end,
                ),
                Trip(
                    vehicle_id=measured.id,
                    external_uid="outside",
                    start_at=end,
                    distance_km=Decimal("100"),
                ),
            ]
        )
        ids = [str(vehicle.id) for vehicle in (zero, missing, measured)]
        session.commit()

    params = {
        "vehicle_ids": [ids[2], ids[0], ids[1], ids[2]],
        "from_day": day.isoformat(),
        "through": day.isoformat(),
    }
    path = "/api/v1/analytics/usage"
    response = client.get(path, params=params)
    assert response.status_code == 200
    data = response.json()
    assert [item["vehicle_id"] for item in data["items"]] == [ids[2], ids[0], ids[1]]
    measured_result, zero_result, missing_result = data["items"]
    assert measured_result["distance_km"] == 13
    assert measured_result["trip_count"] == 2
    assert zero_result["distance_km"] == 0
    assert zero_result["missing_distance"] == 0
    assert missing_result["distance_km"] is None
    assert missing_result["missing_distance"] == 1
    assert data["summary"] == {
        "fuel": None,
        "distance_km": 13,
        "trip_count": 4,
        "active_days": 1,
        "missing_distance": 1,
        "coverage_complete": False,
    }
    repeated = client.get(path, params=params)
    assert repeated.status_code == 200
    assert repeated.json() == data
