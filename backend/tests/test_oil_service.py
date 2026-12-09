from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import uuid4

import pytest
from sqlalchemy import select

from app.core.models import Measurement, Vehicle
from app.modules.fleet.sync import account_key
from app.modules.maintenance.service import WARSAW, calculate
from tests.test_contracts import validate_response

ORIGIN = {"Origin": "http://127.0.0.1:5173"}
BASE = "/api/v1/maintenance/oil"


def seed(app, *, source=None, value=Decimal(112433), stale=False):
    now = datetime.now(UTC)
    with app.state.sessions() as session:
        vehicle = Vehicle(
            source_account=source or account_key(app.state.settings.webfleet_account),
            external_uid=str(uuid4()),
            name="Serwis testowy",
            license_plate="SYN OIL",
        )
        session.add(vehicle)
        session.flush()
        session.add(
            Measurement(
                vehicle_id=vehicle.id,
                received_at=now,
                position_at=now - timedelta(days=1) if stale else now,
                odometer_km=value,
            )
        )
        session.commit()
        return str(vehicle.id)


def change(client, identity, version, day, km, request_id=None):
    return client.post(
        f"{BASE}/{identity}/changes",
        headers=ORIGIN,
        json={
            "version": version,
            "request_id": request_id or str(uuid4()),
            "performed_day": day,
            "odometer_km": km,
            "scope": "oil",
        },
    )


@pytest.mark.parametrize("used,expected", [(9999, "in_time"), (10000, "due"), (10001, "overdue")])
def test_km_boundary(used, expected):
    today = datetime.now(WARSAW).date()
    assert calculate(today, Decimal(1000), today, Decimal(1000 + used))[2] == expected


@pytest.mark.parametrize("days,expected", [(364, "in_time"), (365, "due"), (366, "overdue")])
def test_calendar_boundary(days, expected):
    today = datetime.now(WARSAW).date()
    assert (
        calculate(today - timedelta(days=days), Decimal(1000), today, Decimal(1001))[2] == expected
    )


def test_late_entry_old_history_retry_and_preserved_measurement(logged_in):
    app, client = logged_in
    identity = seed(app)
    today = datetime.now(WARSAW).date()
    assert (
        change(client, identity, 0, (today - timedelta(days=100)).isoformat(), 100000).status_code
        == 200
    )
    request_id = str(uuid4())
    args = (client, identity, 1, (today - timedelta(days=1)).isoformat(), 111000, request_id)
    first = change(*args)
    assert first.status_code == 200 and change(*args).json() == first.json()
    assert (
        change(client, identity, 2, (today - timedelta(days=50)).isoformat(), 105000).status_code
        == 200
    )
    item = client.get(BASE).json()["items"][0]
    assert item["used_km"] == 1433 and item["remaining_km"] == 8567
    assert item["last_service_day"] == (today - timedelta(days=1)).isoformat()
    assert item["current_odometer_km"] == 112433
    history = client.get(f"{BASE}/{identity}/history")
    assert history.json()["total"] == 3
    assert all(row["author"] and row["recorded_at"] for row in history.json()["items"])
    assert (
        change(client, identity, 3, (today - timedelta(days=50)).isoformat(), 105000).status_code
        == 409
    )
    assert (
        change(client, identity, 3, (today - timedelta(days=60)).isoformat(), 120000).status_code
        == 422
    )
    assert change(client, identity, 1, today.isoformat(), 112000).status_code == 409
    validate_response("GET", "/maintenance/oil", client.get(BASE))
    validate_response("GET", "/maintenance/oil/{vehicle_id}/history", history)
    with app.state.sessions() as session:
        assert session.scalar(select(Measurement.odometer_km)) == 112433


def test_stale_reading_retains_known_time_overdue_and_intervals(logged_in):
    app, client = logged_in
    identity = seed(app, stale=True)
    today = datetime.now(WARSAW).date()
    assert (
        change(client, identity, 0, (today - timedelta(days=366)).isoformat(), 111000).status_code
        == 200
    )
    item = client.get(BASE).json()["items"][0]
    assert item["status"] == "overdue" and item["used_km"] is None
    assert item["odometer_warning"] == "stale_odometer" and item["remaining_days"] == -1
    body = {"version": 1, "request_id": str(uuid4()), "interval_km": 5000, "interval_days": 730}
    result = client.put(f"{BASE}/{identity}/interval", headers=ORIGIN, json=body)
    assert result.status_code == 200
    assert (
        client.put(f"{BASE}/{identity}/interval", headers=ORIGIN, json=body).json() == result.json()
    )
    item = client.get(BASE).json()["items"][0]
    assert item["status"] == "insufficient_data" and item["last_service_day"]
    assert client.get(BASE, params={"status": "insufficient_data"}).json()["total"] == 1
    assert client.get(BASE, params={"status": "overdue"}).json()["total"] == 0


def test_manual_value_above_source_does_not_invent_zero(logged_in):
    app, client = logged_in
    identity = seed(app, value=Decimal(1000))
    day = datetime.now(WARSAW).date().isoformat()
    assert change(client, identity, 0, day, 2000).status_code == 200
    item = client.get(BASE).json()["items"][0]
    assert item["used_km"] is None and item["odometer_warning"] == "before_service"


def test_auth_roles_isolation_origin_and_validation(application):
    app, client = application
    identity = seed(app)
    foreign = seed(app, source="foreign")
    assert client.get(BASE).status_code == 401
    client.post(
        "/api/v1/auth/login",
        headers=ORIGIN,
        json={"username": "test-user", "password": "synthetic-test-password"},
    )
    body = {"version": 0, "request_id": str(uuid4()), "interval_km": 10000, "interval_days": 365}
    assert client.put(f"{BASE}/{identity}/interval", json=body).status_code == 403
    assert client.put(f"{BASE}/{foreign}/interval", headers=ORIGIN, json=body).status_code == 404
    assert client.get(f"{BASE}/{foreign}/history").status_code == 404
    for value in (0, -1, True, "NaN", 0.01):
        assert (
            client.put(
                f"{BASE}/{identity}/interval", headers=ORIGIN, json={**body, "interval_km": value}
            ).status_code
            == 422
        )
    assert change(client, identity, 0, "9999-12-31", 1).status_code == 422
    from app.modules.auth.models import User

    with app.state.sessions() as session:
        session.scalar(select(User)).role = "viewer"
        session.commit()
    assert client.get(BASE).json()["total"] == 1
    assert client.put(f"{BASE}/{identity}/interval", headers=ORIGIN, json=body).status_code == 403


def test_pagination_search_and_global_urgency(logged_in):
    app, client = logged_in
    today = datetime.now(WARSAW).date()
    identities = [seed(app, value=Decimal(1000)) for _ in range(3)]
    for i, identity in enumerate(identities):
        assert (
            change(
                client, identity, 0, (today - timedelta(days=i * 200)).isoformat(), 1000
            ).status_code
            == 200
        )
    result = client.get(BASE, params={"page_size": 1}).json()
    assert result["items"][0]["vehicle_id"] == identities[2] and result["total"] == 3
    assert client.get(BASE, params={"q": "SYN OIL"}).json()["total"] == 3
    assert client.get(BASE, params={"q": "%"}).json()["total"] == 0
