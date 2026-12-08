"""SCRUM-109: versioned retention execution, dry-run, holds, DST bounds, and safe audit."""

import json
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from app.core.models import Vehicle
from app.modules.auth.models import User
from app.modules.auth.service import password_hasher
from app.modules.fleet.sync import account_key
from app.modules.trips.models import Trip, TripAnnotation, TripStop

ORIGIN = {"Origin": "http://127.0.0.1:5173"}


def test_retention_skips_categories_without_policy_and_respects_holds_and_dry_run(
    logged_in, caplog
):
    app, client = logged_in
    source = account_key(app.state.settings.webfleet_account)
    old_time = datetime(2025, 3, 30, 1, 30, tzinfo=UTC)  # Warsaw DST spring-forward boundary
    recent_time = datetime.now(UTC) - timedelta(days=5)

    with app.state.sessions() as session:
        v_normal = Vehicle(
            source_account=source, external_uid="ret-v1", name="Auto Retencja", active=True
        )
        v_held = Vehicle(
            source_account=source, external_uid="ret-v2", name="Auto Blokada", active=True
        )
        session.add_all([v_normal, v_held])
        session.flush()
        user_id = session.query(User.id).first()[0]
        t_old_plain = Trip(
            vehicle_id=v_normal.id,
            external_uid="ret-t1",
            start_at=old_time,
            end_at=old_time + timedelta(minutes=20),
            distance_km=Decimal("10.000"),
            start_address="ul. Tajna 1, Gdańsk",
        )
        t_old_annotated = Trip(
            vehicle_id=v_normal.id,
            external_uid="ret-t2",
            start_at=old_time + timedelta(hours=1),
            end_at=old_time + timedelta(hours=2),
            distance_km=Decimal("15.000"),
        )
        t_old_held = Trip(
            vehicle_id=v_held.id,
            external_uid="ret-t3",
            start_at=old_time,
            end_at=old_time + timedelta(minutes=30),
            distance_km=Decimal("8.000"),
        )
        t_recent = Trip(
            vehicle_id=v_normal.id,
            external_uid="ret-t4",
            start_at=recent_time,
            end_at=recent_time + timedelta(minutes=15),
            distance_km=Decimal("5.000"),
        )
        session.add_all([t_old_plain, t_old_annotated, t_old_held, t_recent])
        session.flush()
        session.add(
            TripAnnotation(
                trip_id=t_old_annotated.id,
                purpose="Cel chroniony",
                description=None,
                version=2,
                updated_by=user_id,
                updated_at=old_time,
            )
        )
        session.add(
            TripStop(
                vehicle_id=v_normal.id,
                start_at=old_time,
                end_at=old_time + timedelta(minutes=10),
                duration_seconds=600,
                latitude=54.35,
                longitude=18.64,
                address="ul. Prywatna 99",
            )
        )
        session.commit()
        held_id = str(v_held.id)

    # 1. Missing policy -> 0 deletions for all categories
    empty_res = client.post(
        "/api/v1/privacy/retention/run",
        headers=ORIGIN,
        json={
            "policy": {"policy_version": "v1", "approved_reference": "SCRUM-113-draft"},
            "dry_run": False,
        },
    )
    assert empty_res.status_code == 200
    assert empty_res.json()["categories"]["trips"]["status"] == "skipped_no_policy"
    assert empty_res.json()["categories"]["trips"]["deleted"] == 0

    # 2. Dry-run counts eligible without deleting and respects legal hold + annotations
    policy = {
        "policy_version": "v2",
        "approved_reference": "SCRUM-113-approved",
        "categories": {
            "trips": {"retention_days": 90, "preserve_annotated_trips": True},
            "trip_stops": {"retention_days": 90},
        },
        "legal_hold_vehicle_ids": [held_id],
    }
    dry = client.post(
        "/api/v1/privacy/retention/run",
        headers=ORIGIN,
        json={"policy": policy, "dry_run": True, "batch_size": 10},
    )
    assert dry.status_code == 200
    assert dry.json()["categories"]["trips"]["eligible"] == 1
    assert dry.json()["categories"]["trips"]["skipped_hold"] == 2
    assert dry.json()["categories"]["trips"]["deleted"] == 0
    assert dry.json()["categories"]["trip_stops"]["eligible"] == 1

    # 3. Execute deletes only eligible unheld/unannotated records; audit has no PII/GPS
    with caplog.at_level("INFO", logger="fleet_flow.privacy.retention"):
        exec_res = client.post(
            "/api/v1/privacy/retention/run",
            headers=ORIGIN,
            json={"policy": policy, "dry_run": False, "batch_size": 10},
        )
    assert exec_res.status_code == 200
    assert exec_res.json()["categories"]["trips"]["deleted"] == 1
    assert exec_res.json()["categories"]["trip_stops"]["deleted"] == 1
    assert "Tajna" not in caplog.text
    assert "Prywatna" not in caplog.text
    assert "54.35" not in caplog.text
    records = [
        json.loads(r.message) for r in caplog.records if r.name == "fleet_flow.privacy.retention"
    ]
    assert records[-1]["policy_version"] == "v2"

    # 4. Idempotent second run deletes 0
    rerun = client.post(
        "/api/v1/privacy/retention/run",
        headers=ORIGIN,
        json={"policy": policy, "dry_run": False, "batch_size": 10},
    )
    assert rerun.status_code == 200
    assert rerun.json()["categories"]["trips"]["deleted"] == 0


def test_retention_requires_administrator_role(application):
    app, client = application
    with app.state.sessions() as session:
        session.add(
            User(
                username="editor-ret",
                display_name="Edytor",
                role="editor",
                password_hash=password_hasher.hash("synthetic-editor-pass"),
            )
        )
        session.commit()
    assert (
        client.post(
            "/api/v1/auth/login",
            headers=ORIGIN,
            json={"username": "editor-ret", "password": "synthetic-editor-pass"},
        ).status_code
        == 200
    )
    res = client.post(
        "/api/v1/privacy/retention/run",
        headers=ORIGIN,
        json={
            "policy": {"policy_version": "v1", "approved_reference": "SCRUM-113"},
            "dry_run": True,
        },
    )
    assert res.status_code == 403


def test_retention_batch_progresses_past_held_records_and_deletes_password_resets(logged_in):
    from app.modules.auth.models import PasswordReset

    app, client = logged_in
    source = account_key(app.state.settings.webfleet_account)
    very_old = datetime(2025, 1, 1, 10, 0, tzinfo=UTC)
    older = datetime(2025, 1, 2, 10, 0, tzinfo=UTC)

    with app.state.sessions() as session:
        v_held = Vehicle(source_account=source, external_uid="b-held", name="Held", active=True)
        v_ok = Vehicle(source_account=source, external_uid="b-ok", name="Ok", active=True)
        session.add_all([v_held, v_ok])
        session.flush()
        user_id = session.query(User.id).first()[0]
        session.add_all(
            [
                Trip(
                    vehicle_id=v_held.id,
                    external_uid="b-t-held",
                    start_at=very_old,
                    end_at=very_old + timedelta(minutes=10),
                    distance_km=Decimal("5.000"),
                ),
                Trip(
                    vehicle_id=v_ok.id,
                    external_uid="b-t-ok",
                    start_at=older,
                    end_at=older + timedelta(minutes=10),
                    distance_km=Decimal("6.000"),
                ),
                PasswordReset(
                    token_hash="a" * 64,
                    user_id=user_id,
                    expires_at=very_old,
                ),
            ]
        )
        session.commit()
        held_id = str(v_held.id)

    res = client.post(
        "/api/v1/privacy/retention/run",
        headers=ORIGIN,
        json={
            "policy": {
                "policy_version": "v3",
                "approved_reference": "SCRUM-109-batch",
                "categories": {
                    "trips": {"retention_days": 30, "preserve_annotated_trips": True},
                    "password_reset_tokens": {"retention_days": 30},
                },
                "legal_hold_vehicle_ids": [held_id],
            },
            "dry_run": False,
            "batch_size": 1,
        },
    )
    assert res.status_code == 200
    body = res.json()["categories"]
    assert body["trips"]["deleted"] == 1
    assert body["trips"]["skipped_hold"] == 1
    assert body["password_reset_tokens"]["deleted"] == 1
