"""SCRUM-218: check both HTTP representations against independent control values."""

import csv
import io
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from app.core.models import Driver, Vehicle
from app.modules.auth.models import User
from app.modules.fleet.sync import account_key
from app.modules.trips.models import Trip, TripStop

REPORT = "/api/v1/analytics/reports/fleet"
EXPORT = REPORT + "/export.csv"
DAY = "2026-12-01"
WINDOW = {"from_day": DAY, "through": DAY, "sort": "distance_km", "order": "desc"}
HEADER = [
    "Pojazd",
    "Numer rejestracyjny",
    "Okres od (Europe/Warsaw)",
    "Okres do (Europe/Warsaw)",
    "Dystans [km]",
    "Liczba przejazdów",
    "Czas jazdy [min]",
    "Czas postoju [min]",
    "Dni z przejazdem",
    "Przejazdy bez dystansu",
    "Kierowcy",
]
A = ["Łódź, północ", "GD 218A", DAY, DAY, "12.345", "2", "3.0", "2.0", "1", "1", "Żaneta"]
B = ["Gdańsk", "GD 218B", DAY, DAY, "2.005", "1", "1.5", "", "1", "0", "Żaneta"]
C = ["Gdańsk", "GD 218B", DAY, DAY, "3.005", "2", "2.5", "", "1", "0", "Piotr, Żaneta"]
ALL = (2, 15.35, 4, 330, 120, 1, 1)


@pytest.fixture
def fleet(application):
    app, client = application
    source = account_key(app.state.settings.webfleet_account)
    with app.state.sessions() as session:
        session.query(User).one().role = "viewer"

        def vehicle(key, name, account=source):
            return Vehicle(
                source_account=account,
                external_uid=f"csv-{key}",
                name=name,
                license_plate=f"GD 218{key}",
                active=True,
            )

        def driver(key, name, account=source):
            return Driver(
                source_account=account,
                display_name=name,
                identifier=key,
                identifier_key=key,
                active=True,
            )

        a = vehicle("A", "Łódź, północ")
        b = vehicle("B", "Gdańsk")
        other = vehicle("X", "Poza flotą", "other-source")
        first = driver("first", "Żaneta")
        second = driver("second", "Piotr")
        foreign = driver("foreign", "Obcy", "other-source")
        session.add_all([a, b, other, first, second, foreign])
        session.flush()

        # Warsaw midnight is 23:00 UTC on the preceding day in December.
        midnight = datetime(2026, 11, 30, 23, tzinfo=UTC)

        def trip(key, car, person, offset, seconds, km):
            start = midnight + timedelta(seconds=offset)
            session.add(
                Trip(
                    vehicle_id=car.id,
                    driver_id=person.id,
                    external_uid=key,
                    start_at=start,
                    end_at=start + timedelta(seconds=seconds),
                    distance_km=None if km is None else Decimal(km),
                )
            )

        trip("before", a, first, -60, 60, "800")
        trip("start", a, first, 0, 120, "12.345")
        trip("missing", a, first, 600, 60, None)
        trip("second-driver", b, second, 3600, 60, "1")
        trip("late", b, first, 86310, 90, "2.005")
        trip("after", b, first, 86400, 60, "900")
        trip("foreign", other, foreign, 300, 60, "700")
        session.add(
            TripStop(
                vehicle_id=a.id,
                start_at=midnight + timedelta(seconds=120),
                end_at=midnight + timedelta(seconds=240),
                duration_seconds=120,
            )
        )
        ids = tuple(str(record.id) for record in (a, b, first, second, other, foreign))
        session.commit()

    login = client.post(
        "/api/v1/auth/login",
        headers={"Origin": "http://127.0.0.1:5173"},
        json={"username": "test-user", "password": "synthetic-test-password"},
    )
    assert login.status_code == 200
    return client, ids


def _check(client, params, expected, totals):
    vehicles, distance, trips, driving, stops, days, missing = totals
    rows = []
    for page in range(1, vehicles + 2):
        response = client.get(REPORT, params={**params, "page": page, "page_size": 1})
        assert response.status_code == 200
        data = response.json()
        assert data["timezone"] == "Europe/Warsaw"
        assert data["page"] == page
        assert data["total"] == vehicles
        assert data["summary"] == {
            "total_vehicles": vehicles,
            "distance_km": distance,
            "trip_count": trips,
            "driving_seconds": driving,
            "stop_seconds": stops,
            "active_days": days,
            "missing_distance": missing,
        }
        assert len(data["items"]) == (1 if page <= vehicles else 0)
        for item in data["items"]:
            km = item["distance_km"]
            stop = item["stop_seconds"]
            rows.append(
                [
                    item["vehicle_name"],
                    item["license_plate"],
                    data["from_day"],
                    data["through"],
                    "" if km is None else f"{km:.3f}",
                    str(item["trip_count"]),
                    f"{item['driving_seconds'] / 60:.1f}",
                    "" if stop is None else f"{stop / 60:.1f}",
                    str(item["active_days"]),
                    str(item["missing_distance"]),
                    ", ".join(item["drivers"]),
                ]
            )
    assert rows == expected
    export = client.get(EXPORT, params=params)
    assert export.status_code == 200
    assert export.headers["content-type"].startswith("text/csv")
    assert export.content.startswith(b"\xef\xbb\xbf")
    parsed = list(csv.reader(io.StringIO(export.content.decode("utf-8-sig"), newline="")))
    assert parsed == [HEADER, *rows]


def test_all_pages_and_sort_direction(fleet):
    client, _ = fleet
    _check(client, WINDOW, [A, C], ALL)
    _check(client, {**WINDOW, "order": "asc"}, [C, A], ALL)


def test_driver_across_pages_and_vehicle_intersection(fleet):
    client, (a, b, first, second, _, _) = fleet
    filtered = {**WINDOW, "driver_id": first}
    # Stops belong to vehicles only. The driver view leaves this cell blank.
    driver_a = [*A[:7], "", *A[8:]]
    _check(client, filtered, [driver_a, B], (2, 14.35, 3, 270, None, 1, 1))
    _check(client, {**filtered, "vehicle_id": b}, [B], (1, 2.005, 1, 90, None, 1, 0))
    _check(client, {**WINDOW, "vehicle_id": a}, [A], (1, 12.345, 2, 180, 120, 1, 1))
    empty = {**WINDOW, "vehicle_id": a, "driver_id": second}
    _check(client, empty, [], (0, None, 0, None, None, 0, 0))


@pytest.mark.parametrize("endpoint", [REPORT, EXPORT])
def test_viewer_cannot_select_another_source(fleet, endpoint):
    client, (*_, vehicle, driver) = fleet
    for field, value in (("vehicle_id", vehicle), ("driver_id", driver)):
        response = client.get(endpoint, params={**WINDOW, field: value})
        assert response.status_code == 404
        assert "Poza flotą" not in response.text
        assert "Obcy" not in response.text
