"""Reject incompatible card combinations without partially moving source records."""

from datetime import UTC, date, datetime
from uuid import UUID

import pytest
from sqlalchemy import func, select

from app.core.models import Vehicle
from app.modules.audit.models import AuditEvent
from app.modules.fleet.sync import account_key
from app.modules.trips.models import Trip

ORIGIN = {"Origin": "http://127.0.0.1:5173"}


@pytest.mark.parametrize("fixture_name", ["logged_in", "postgres_logged_in"])
@pytest.mark.parametrize("case", ["weights", "registration_dates"])
def test_link_rejects_inconsistent_combination_without_partial_writes(request, fixture_name, case):
    app, client = request.getfixturevalue(fixture_name)
    source_fields = (
        {"gross_weight_kg": 7500, "curb_weight_kg": 5000}
        if case == "weights"
        else {
            "first_registration_on": date(2018, 1, 1),
            "first_registration_pl_on": date(2019, 1, 1),
        }
    )
    manual_fields = (
        {"gross_weight_kg": 3500} if case == "weights" else {"first_registration_on": "2020-01-01"}
    )
    with app.state.sessions() as session:
        source = Vehicle(
            source_account=account_key(app.state.settings.webfleet_account),
            external_uid="synthetic-link-consistency",
            name="Synthetic source",
            license_plate="SYN LINK",
            **source_fields,
        )
        session.add(source)
        session.flush()
        source_id = source.id
        trip = Trip(
            vehicle_id=source_id, external_uid="synthetic-source-trip", start_at=datetime.now(UTC)
        )
        session.add(trip)
        session.commit()
        trip_id = trip.id
    response = client.post(
        "/api/v1/fleet/vehicles",
        headers=ORIGIN,
        json={
            "name": "Synthetic manual",
            "license_plate": "SYN LINK",
            "allow_source_duplicate": True,
            **manual_fields,
        },
    )
    assert response.status_code == 201
    manual_id = UUID(response.json()["id"])

    def snapshot():
        with app.state.sessions() as session:
            return {
                "cards": [
                    tuple(
                        getattr(session.get(Vehicle, ident), column.key)
                        for column in Vehicle.__table__.columns
                    )
                    for ident in (source_id, manual_id)
                ],
                "trip_vehicle": session.get(Trip, trip_id).vehicle_id,
                "audit_count": session.scalar(select(func.count()).select_from(AuditEvent)),
            }

    before = snapshot()
    result = client.post(
        f"/api/v1/fleet/vehicles/{manual_id}/link-source",
        headers=ORIGIN,
        json={"source_vehicle_id": str(source_id), "card_version": response.json()["card_version"]},
    )
    assert result.status_code == 409
    assert result.json()["error"]["code"] == "LINK_CONFLICT"
    expected_field = "curb_weight_kg" if case == "weights" else "first_registration_pl_on"
    assert expected_field in result.json()["error"]["fields"]
    assert snapshot() == before
