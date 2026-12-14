import base64
from datetime import time

from sqlalchemy import func, select
from test_contracts import validate_response
from test_trip_file_import import row, seed, workbook

from app.core.models import Vehicle
from app.modules.auth.models import User
from app.modules.trips.models import Trip

ORIGIN = {"Origin": "http://127.0.0.1:5173"}
PREFIX = "/api/v1/trips/file-imports"


def body(rows, **kwargs):
    return {"files": [base64.b64encode(workbook(rows)).decode()], **kwargs}


def test_preview_is_read_only_commit_is_idempotent_and_preserves_known_missing_values(logged_in):
    app, client = logged_in
    seed(app)
    data = body([row(**{"Odległość [km]": None})])
    response = client.post(PREFIX + "/preview", headers=ORIGIN, json=data)
    assert response.status_code == 200
    validate_response("POST", "/trips/file-imports/preview", response)
    plan = response.json()
    assert plan["can_commit"] and plan["summary"]["new_trips"] == 1
    with app.state.sessions() as session:
        assert session.scalar(select(func.count()).select_from(Trip)) == 0
    data["expected_plan"] = plan["plan_sha256"]
    response = client.post(PREFIX + "/commit", headers=ORIGIN, json=data)
    assert response.status_code == 200
    validate_response("POST", "/trips/file-imports/commit", response)
    assert response.json()["new_trips"] == 1
    repeated = client.post(PREFIX + "/commit", headers=ORIGIN, json=data)
    assert repeated.json()["already_imported"]
    with app.state.sessions() as session:
        trip = session.scalar(select(Trip))
        assert trip.distance_km is None
        assert session.scalar(select(func.count()).select_from(Trip)) == 1


def test_overlapping_rows_require_an_explicit_omission_and_new_preview(logged_in):
    app, client = logged_in
    seed(app)
    data = body([row(), row(**{"Czas rozpoczęcia": time(9, 30)})])
    plan = client.post(PREFIX + "/preview", headers=ORIGIN, json=data).json()
    assert not plan["can_commit"]
    assert plan["summary"]["conflicts"] == 2
    blocked = client.post(
        PREFIX + "/commit", headers=ORIGIN, json={**data, "expected_plan": plan["plan_sha256"]}
    )
    assert blocked.status_code == 422
    omitted = {**data, "omitted": [{"file": 1, "row": 3}]}
    new = client.post(PREFIX + "/preview", headers=ORIGIN, json=omitted).json()
    assert new["can_commit"] and new["omitted_rows"] == 1
    changed = client.post(
        PREFIX + "/commit", headers=ORIGIN, json={**omitted, "expected_plan": plan["plan_sha256"]}
    )
    assert changed.status_code == 409
    saved = client.post(
        PREFIX + "/commit", headers=ORIGIN, json={**omitted, "expected_plan": new["plan_sha256"]}
    )
    assert saved.status_code == 200
    assert saved.json()["new_trips"] == 1


def test_mapping_is_explicit_scoped_and_stale_vehicle_versions_invalidate_preview(logged_in):
    app, client = logged_in
    source, vehicle_id = seed(app)
    data = body([row(**{"Pojazd": "Unknown synthetic vehicle"})])
    plan = client.post(PREFIX + "/preview", headers=ORIGIN, json=data).json()
    assert plan["unmatched"] == ["Unknown synthetic vehicle"]
    mapped = {**data, "mapping": {"Unknown synthetic vehicle": str(vehicle_id)}}
    plan = client.post(PREFIX + "/preview", headers=ORIGIN, json=mapped).json()
    assert plan["can_commit"]
    with app.state.sessions() as session:
        vehicle = session.get(Vehicle, vehicle_id)
        vehicle.card_version += 1
        other = Vehicle(source_account="other-source", name="Other", active=True, is_manual=True)
        session.add(other)
        session.commit()
        other_id = other.id
    assert (
        client.post(
            PREFIX + "/commit",
            headers=ORIGIN,
            json={**mapped, "expected_plan": plan["plan_sha256"]},
        ).status_code
        == 409
    )
    denied = client.post(
        PREFIX + "/preview",
        headers=ORIGIN,
        json={**data, "mapping": {"Unknown synthetic vehicle": str(other_id)}},
    )
    assert denied.status_code == 422
    assert denied.json()["error"]["code"] == "MAPPING_OUTSIDE_SOURCE"


def test_auth_origin_limits_and_validation_never_echo_uploaded_content(logged_in, monkeypatch):
    app, client = logged_in
    assert client.post(PREFIX + "/preview", json=body([row()])).status_code == 403
    bad = {"files": ["sensitive-invalid-base64"]}
    response = client.post(PREFIX + "/preview", headers=ORIGIN, json=bad)
    assert response.status_code == 422
    assert "sensitive-invalid-base64" not in response.text
    unknown = client.post(
        PREFIX + "/preview", headers=ORIGIN, json=body([row()], omitted=[{"file": 1, "row": 999}])
    )
    assert unknown.status_code == 422
    monkeypatch.setattr("app.modules.trips.file_upload.MAX_BODY", 5)
    assert client.post(PREFIX + "/preview", headers=ORIGIN, json=bad).status_code == 413
    with app.state.sessions() as session:
        user = session.scalar(select(User).where(User.username == "test-user"))
        user.role = "viewer"
        session.commit()
    assert client.post(PREFIX + "/preview", headers=ORIGIN, json=bad).status_code == 403
    client.cookies.clear()
    assert client.post(PREFIX + "/preview", headers=ORIGIN, json=bad).status_code == 401
