"""SCRUM-87: shared append-only audit trail tests (transactions, rollback, scoping, redaction)."""

import json
import os
import subprocess
import sys
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import DBAPIError

from app.core.models import SyncState, Vehicle
from app.modules.audit.service import record_audit_event, sanitize_changes
from app.modules.auth.models import User
from app.modules.auth.service import password_hasher
from app.modules.fleet.sync import account_key, apply_records
from app.modules.trips.models import Trip

ORIGIN = {"Origin": "http://127.0.0.1:5173"}


def test_business_operations_record_audit_trail_and_import_is_distinguished(logged_in):
    app, client = logged_in
    now = datetime.now(UTC)
    source = account_key(app.state.settings.webfleet_account)

    # 1. WEBFLEET import creates actor_type == "import" without raw GPS coordinates.
    with app.state.sessions() as session:
        session.add(SyncState(source_account=source, last_success_at=now))
        apply_records(
            session,
            source,
            {
                "wf-secret-object-uid": {
                    "objectuid": "wf-secret-object-uid",
                    "objectname": "Renault Import",
                    "objectno": "WF-01",
                    "licenseplatenumber": "GD 100WF",
                    "vehicletype": "van",
                }
            },
            {},
            now,
        )
        imported = session.scalar(
            select(Vehicle).where(Vehicle.external_uid == "wf-secret-object-uid")
        )
        trip = Trip(
            vehicle_id=imported.id,
            external_uid="wf-trip-audit",
            start_at=now - timedelta(hours=2),
            end_at=now - timedelta(hours=1),
            distance_km=Decimal("31.4"),
        )
        session.add(trip)
        session.commit()
        imported_id = str(imported.id)
        trip_id = str(trip.id)

    # 2. Manual vehicle creation + odometer update + card edit with explicit correlation ID.
    manual = client.post(
        "/api/v1/fleet/vehicles",
        headers={**ORIGIN, "X-Correlation-ID": "corr-manual-create-01"},
        json={
            "name": "Skoda Ręczna Audyt",
            "license_plate": "GD 777AU",
            "gross_weight_kg": 2200,
        },
    )
    assert manual.status_code == 201
    manual_id = manual.json()["id"]

    odo = client.put(
        f"/api/v1/fleet/vehicles/{manual_id}/odometer",
        headers=ORIGIN,
        json={
            "card_version": manual.json()["card_version"],
            "odometer_km": 12500.5,
            "recorded_on": "2026-11-25",
        },
    )
    assert odo.status_code == 200

    card_patch = client.patch(
        f"/api/v1/fleet/vehicles/{imported_id}",
        headers=ORIGIN,
        json={"card_version": 1, "make": "Renault", "gross_weight_kg": 3500},
    )
    assert card_patch.status_code == 200

    # 3. Driver creation, assignment to imported vehicle, trip annotation update, assignment close.
    drv = client.post(
        "/api/v1/drivers",
        headers=ORIGIN,
        json={
            "first_name": "Kamil",
            "last_name": "Audytowy",
            "identifier": "SYN-AUD-1",
            "phone": "+48 600 700 800",
            "email": "kamil.private@example.com",
            "categories": ["B"],
        },
    ).json()
    assign_res = client.post(
        f"/api/v1/drivers/{drv['id']}/assignments",
        headers=ORIGIN,
        json={"version": drv["version"], "vehicle_id": imported_id},
    )
    assert assign_res.status_code == 201

    trip_res = client.patch(
        f"/api/v1/trips/{trip_id}/annotation",
        headers=ORIGIN,
        json={"version": 1, "purpose": " Serwis klienta ", "driver_id": drv["id"]},
    )
    assert trip_res.status_code == 200

    close_res = client.patch(
        f"/api/v1/drivers/{drv['id']}/assignments/{assign_res.json()['assignment']['id']}/close",
        headers=ORIGIN,
        json={"version": assign_res.json()["driver_version"]},
    )
    assert close_res.status_code == 200

    # 4. Per-vehicle audit query returns imported + card + assignment + trip annotation events!
    veh_events = client.get(f"/api/v1/audit/events?vehicle_id={imported_id}").json()
    ops = [item["operation"] for item in veh_events["items"]]
    assert "vehicle.imported" in ops
    assert "vehicle.updated" in ops
    assert "driver_assignment.created" in ops
    assert "trip_annotation.updated" in ops
    assert "driver_assignment.closed" in ops

    import_ev = next(
        item for item in veh_events["items"] if item["operation"] == "vehicle.imported"
    )
    assert import_ev["actor_type"] == "import"
    assert import_ev["actor"] is None
    assert "wf-secret-object-uid" not in json.dumps(veh_events)

    # 5. Correlation ID propagation & privacy redaction (no raw phone/email in driver audit).
    manual_events = client.get(f"/api/v1/audit/events?vehicle_id={manual_id}").json()
    created_ev = next(
        item for item in manual_events["items"] if item["operation"] == "vehicle.created"
    )
    assert created_ev["correlation_id"] == "corr-manual-create-01"
    assert any(item["operation"] == "vehicle.odometer_updated" for item in manual_events["items"])

    driver_events = client.get("/api/v1/audit/events?entity_type=driver").json()
    serialized_drv_audit = json.dumps(driver_events)
    assert "+48 600 700 800" not in serialized_drv_audit
    assert "kamil.private@example.com" not in serialized_drv_audit
    assert driver_events["items"][0]["changes"]["phone_configured"]["after"] is True

    # 6. Filter by actor_type=import vs actor_type=user and actor_id.
    only_imports = client.get("/api/v1/audit/events?actor_type=import").json()
    assert only_imports["total"] == 1
    assert only_imports["items"][0]["operation"] == "vehicle.imported"

    actors = client.get("/api/v1/audit/actors").json()["items"]
    assert len(actors) == 1
    by_actor = client.get(f"/api/v1/audit/events?actor_id={actors[0]['id']}").json()
    assert by_actor["total"] >= 5
    assert all(item["actor_type"] == "user" for item in by_actor["items"])


def test_atomic_rollback_leaves_no_audit_trace_and_mutations_are_forbidden(logged_in):
    app, client = logged_in
    source = account_key(app.state.settings.webfleet_account)

    # Atomic rollback in business session leaves zero orphan audit events.
    with app.state.sessions() as session:
        user = session.scalar(select(User).where(User.username == "test-user"))
        temp_vehicle = Vehicle(
            source_account=source,
            is_manual=True,
            name="Niezapisany",
            license_plate="SYN ROLL 1",
        )
        session.add(temp_vehicle)
        session.flush()
        record_audit_event(
            session,
            entity_type="vehicle",
            entity_id=temp_vehicle.id,
            vehicle_id=temp_vehicle.id,
            operation="vehicle.created",
            actor_id=user.id,
            source_account=source,
            changes={"name": {"before": None, "after": "Niezapisany"}},
        )
        session.flush()
        session.rollback()

    events = client.get("/api/v1/audit/events?entity_type=vehicle").json()
    assert events["total"] == 0

    # Create one real event, then verify HTTP write methods and DB UPDATE/DELETE are blocked!
    created = client.post(
        "/api/v1/fleet/vehicles",
        headers=ORIGIN,
        json={"name": "Trwały ślad", "license_plate": "SYN IMM 01"},
    )
    assert created.status_code == 201
    event_list = client.get("/api/v1/audit/events?entity_type=vehicle").json()
    assert event_list["total"] == 1
    event_id = event_list["items"][0]["id"]

    for method in ("POST", "PUT", "PATCH", "DELETE"):
        assert client.request(method, "/api/v1/audit/events", headers=ORIGIN).status_code == 405
        assert client.request(
            method, f"/api/v1/audit/events/{event_id}", headers=ORIGIN
        ).status_code in (404, 405)

    # SQLite DB trigger blocks raw SQL UPDATE and DELETE.
    with app.state.sessions() as session:
        with pytest.raises(DBAPIError, match="append-only"):
            session.execute(
                text("UPDATE audit_events SET operation = 'tampered' WHERE id = :id"),
                {"id": event_id.replace("-", "")},
            )
        session.rollback()
        with pytest.raises(DBAPIError, match="append-only"):
            session.execute(text("DELETE FROM audit_events"))
        session.rollback()


def test_sensitive_fields_and_card_numbers_never_enter_audit_log(logged_in):
    _, client = logged_in

    for forbidden_field in (
        "password",
        "password_hash",
        "token",
        "token_hash",
        "api_key",
        "pin",
        "card_number",
        "latitude",
        "longitude",
        "storage_key",
        "external_uid",
    ):
        with pytest.raises(ValueError, match="not permitted"):
            sanitize_changes("vehicle", {forbidden_field: {"before": None, "after": "secret"}})

    # Accidental PAN-like string inside a free-text description is masked.
    masked = sanitize_changes(
        "trip_annotation",
        {"description": {"before": None, "after": "Karta 1234 5678 9012 3456 PIN"}},
    )
    assert "1234 5678 9012 3456" not in json.dumps(masked)
    assert "[REDACTED_CARD]" in masked["description"]["after"]

    # Password change and failed login record security events without storing secrets/tokens.
    bad_login = client.post(
        "/api/v1/auth/login",
        headers=ORIGIN,
        json={"username": "test-user", "password": "wrong-super-secret-password"},
    )
    assert bad_login.status_code == 401

    pwd_change = client.post(
        "/api/v1/auth/password/change",
        headers=ORIGIN,
        json={
            "current_password": "synthetic-test-password",
            "new_password": "new-synthetic-password-123",
        },
    )
    assert pwd_change.status_code == 200

    all_events = client.get("/api/v1/audit/events").json()
    raw_dump = json.dumps(all_events)
    assert "wrong-super-secret-password" not in raw_dump
    assert "synthetic-test-password" not in raw_dump
    assert "new-synthetic-password-123" not in raw_dump
    ops = {item["operation"] for item in all_events["items"]}
    assert "auth.login_succeeded" in ops
    assert "auth.login_failed" in ops
    assert "auth.password_changed" in ops


def test_access_control_and_source_scoping_hide_foreign_and_other_users_events(logged_in):
    app, client = logged_in

    with app.state.sessions() as session:
        me = session.scalar(select(User).where(User.username == "test-user"))
        me.role = "editor"
        other_user = User(
            username="other-editor",
            display_name="Inny Edytor",
            role="editor",
            password_hash=password_hasher.hash("other-synthetic-password"),
        )
        foreign_vehicle = Vehicle(
            source_account=account_key("foreign-webfleet-tenant"),
            is_manual=True,
            name="Obcy Pojazd",
            license_plate="OBCY 001",
        )
        session.add_all([other_user, foreign_vehicle])
        session.flush()
        record_audit_event(
            session,
            entity_type="vehicle",
            entity_id=foreign_vehicle.id,
            vehicle_id=foreign_vehicle.id,
            operation="vehicle.created",
            actor_id=other_user.id,
            source_account=foreign_vehicle.source_account,
            changes={"name": {"before": None, "after": "Obcy Pojazd"}},
        )
        record_audit_event(
            session,
            entity_type="user_session",
            entity_id=other_user.id,
            operation="auth.login_succeeded",
            actor_id=other_user.id,
            changes={"action": {"before": None, "after": "login_succeeded"}},
        )
        session.commit()
        foreign_vid = str(foreign_vehicle.id)
        other_uid = str(other_user.id)

    # Current user (editor) must NOT see foreign-source vehicle events or other_user's auth events!
    visible = client.get("/api/v1/audit/events").json()
    dump = json.dumps(visible)
    assert "Obcy Pojazd" not in dump
    assert other_uid not in dump
    assert client.get(f"/api/v1/audit/events?vehicle_id={foreign_vid}").status_code == 404

    # Admin sees security events across accounts, still never foreign fleet sources!
    with app.state.sessions() as session:
        me = session.scalar(select(User).where(User.username == "test-user"))
        me.role = "admin"
        session.commit()
    admin_visible = client.get("/api/v1/audit/events?entity_type=user_session").json()
    assert any(item["entity_id"] == other_uid for item in admin_visible["items"])
    assert client.get(f"/api/v1/audit/events?vehicle_id={foreign_vid}").status_code == 404

    # Unauthenticated access is denied (401).
    client.post("/api/v1/auth/logout", headers=ORIGIN)
    assert client.get("/api/v1/audit/events").status_code == 401
    assert client.get("/api/v1/audit/actors").status_code == 401


def test_postgres_migration_0016_append_only_trigger_and_controlled_retention():
    db_url = os.environ.get("TEST_DATABASE_URL")
    if not db_url or not db_url.startswith("postgresql"):
        pytest.skip("PostgreSQL migration check")
    assert make_url(db_url).database.startswith("fleet_flow_test")
    environment = {**os.environ, "DATABASE_URL": db_url, "SYNC_ENABLED": "false"}

    def run_alembic(*args):
        return subprocess.run(
            [sys.executable, "-m", "alembic", *args],
            env=environment,
            capture_output=True,
            text=True,
        )

    assert run_alembic("downgrade", "base").returncode == 0
    assert run_alembic("upgrade", "head").returncode == 0
    engine = create_engine(db_url)
    event_uuid = uuid4()
    event_id_str = str(event_uuid)
    web_role = f"fleet_flow_web_test_{uuid4().hex[:10]}"
    try:
        with engine.begin() as conn:
            conn.execute(
                text(
                    "INSERT INTO audit_events (id, occurred_at, source_account, actor_id, "
                    "actor_type, entity_type, entity_id, vehicle_id, operation, outcome, "
                    "correlation_id, changes) VALUES (:id, now(), 'syn', NULL, 'import', "
                    "'vehicle', :entity_id, NULL, 'vehicle.imported', 'succeeded', 'corr-pg', '{}')"
                ),
                {"id": event_uuid, "entity_id": event_id_str},
            )

        # Separate non-superuser web role proof (REVOKE PUBLIC alone is not sufficient):
        # web role gets ONLY SELECT/INSERT on audit_events; UPDATE, DELETE, TRUNCATE,
        # disabling/dropping the trigger, and SET ROLE fleet_flow_audit_retention MUST fail.
        with engine.begin() as conn:
            conn.execute(
                text(
                    f"CREATE ROLE {web_role} NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT"
                )
            )
            conn.execute(text(f"GRANT USAGE ON SCHEMA public TO {web_role}"))
            conn.execute(text(f"GRANT SELECT, INSERT ON TABLE audit_events TO {web_role}"))

        web_insert_id = uuid4()
        with engine.begin() as conn:
            conn.execute(text(f"SET LOCAL ROLE {web_role}"))
            assert conn.execute(text("SELECT count(*) FROM audit_events")).scalar_one() >= 1
            conn.execute(
                text(
                    "INSERT INTO audit_events (id, occurred_at, source_account, actor_id, "
                    "actor_type, entity_type, entity_id, vehicle_id, operation, outcome, "
                    "correlation_id, changes) VALUES (:id, now(), 'syn', NULL, 'user', "
                    "'vehicle', :entity_id, NULL, 'vehicle.updated', 'succeeded', 'corr-web', '{}')"
                ),
                {"id": web_insert_id, "entity_id": str(web_insert_id)},
            )

        for forbidden_sql, pattern in (
            (
                "UPDATE audit_events SET operation = 'hacked' WHERE id = :id",
                "permission denied|append-only",
            ),
            (
                "DELETE FROM audit_events WHERE id = :id",
                "permission denied|append-only",
            ),
            (
                "TRUNCATE TABLE audit_events",
                "permission denied",
            ),
            (
                "ALTER TABLE audit_events DISABLE TRIGGER trg_audit_events_append_only",
                "must be owner|permission denied",
            ),
            (
                "DROP TRIGGER trg_audit_events_append_only ON audit_events",
                "must be owner|permission denied",
            ),
            (
                "SET LOCAL ROLE fleet_flow_audit_retention",
                "permission denied",
            ),
        ):
            with pytest.raises(DBAPIError, match=pattern):
                with engine.begin() as conn:
                    # SET ROLE is checked against session_user, so act as a real web login
                    # (SESSION AUTHORIZATION) instead of the superuser that runs the test.
                    conn.execute(text(f"SET LOCAL SESSION AUTHORIZATION {web_role}"))
                    conn.execute(text(forbidden_sql), {"id": event_uuid})

        with pytest.raises(DBAPIError, match="permission denied|append-only"):
            with engine.begin() as conn:
                conn.execute(text(f"SET LOCAL ROLE {web_role}"))
                conn.execute(text("SET LOCAL fleet_flow.audit_maintenance = 'allow'"))
                conn.execute(
                    text("DELETE FROM audit_events WHERE id = :id"),
                    {"id": event_uuid},
                )

        # PostgreSQL trigger blocks both UPDATE and DELETE for normal application sessions!
        with pytest.raises(DBAPIError, match="append-only"):
            with engine.begin() as conn:
                conn.execute(
                    text("UPDATE audit_events SET operation = 'hacked' WHERE id = :id"),
                    {"id": event_uuid},
                )
        with pytest.raises(DBAPIError, match="append-only"):
            with engine.begin() as conn:
                conn.execute(
                    text("DELETE FROM audit_events WHERE id = :id"),
                    {"id": event_uuid},
                )

        # Controlled maintenance parameter + dedicated retention role allows legal retention
        # cleanup in an admin transaction, while normal roles and UPDATE remain blocked!
        with engine.begin() as conn:
            conn.execute(text("SET LOCAL fleet_flow.audit_maintenance = 'allow'"))
            with pytest.raises(DBAPIError, match="append-only"):
                conn.execute(
                    text("DELETE FROM audit_events WHERE id = :id"),
                    {"id": event_uuid},
                )

        with engine.begin() as conn:
            conn.execute(text("GRANT fleet_flow_audit_retention TO CURRENT_USER"))
            conn.execute(text("SET LOCAL ROLE fleet_flow_audit_retention"))
            conn.execute(text("SET LOCAL fleet_flow.audit_maintenance = 'allow'"))
            with pytest.raises(DBAPIError, match="append-only|permission denied"):
                conn.execute(
                    text("UPDATE audit_events SET operation = 'hacked' WHERE id = :id"),
                    {"id": event_uuid},
                )

        with engine.begin() as conn:
            conn.execute(text("SET LOCAL ROLE fleet_flow_audit_retention"))
            conn.execute(text("SET LOCAL fleet_flow.audit_maintenance = 'allow'"))
            conn.execute(
                text("DELETE FROM audit_events WHERE id IN (:id1, :id2)"),
                {"id1": event_uuid, "id2": web_insert_id},
            )

        # Downgrade must refuse to drop a non-empty audit_events table!
        with engine.begin() as conn:
            conn.execute(
                text(
                    "INSERT INTO audit_events (id, occurred_at, source_account, actor_id, "
                    "actor_type, entity_type, entity_id, vehicle_id, operation, outcome, "
                    "correlation_id, changes) VALUES (:id, now(), 'syn', NULL, 'import', "
                    "'vehicle', :entity_id, NULL, 'vehicle.imported', 'succeeded', 'corr-pg', '{}')"
                ),
                {"id": event_uuid, "entity_id": event_id_str},
            )
        failed_dg = run_alembic("downgrade", "base")
        assert failed_dg.returncode != 0
        assert "SCRUM-87" in (failed_dg.stderr + failed_dg.stdout)

        with engine.begin() as conn:
            conn.execute(text("SET LOCAL ROLE fleet_flow_audit_retention"))
            conn.execute(text("SET LOCAL fleet_flow.audit_maintenance = 'allow'"))
            conn.execute(
                text("DELETE FROM audit_events WHERE id = :id"),
                {"id": event_uuid},
            )
        assert run_alembic("downgrade", "base").returncode == 0
        assert run_alembic("upgrade", "head").returncode == 0
    finally:
        with engine.begin() as conn:
            conn.execute(
                text(f"REVOKE ALL PRIVILEGES ON ALL TABLES IN SCHEMA public FROM {web_role}")
            )
            conn.execute(text(f"REVOKE USAGE ON SCHEMA public FROM {web_role}"))
            conn.execute(text(f"DROP ROLE IF EXISTS {web_role}"))
        run_alembic("downgrade", "base")
        run_alembic("upgrade", "head")
        engine.dispose()


def test_audit_date_bounds_and_correlation_normalization(logged_in):
    _, client = logged_in
    for params in [{"from": "0001-01-01"}, {"to": "9999-12-31"}]:
        resp = client.get("/api/v1/audit/events", params=params)
        assert resp.status_code == 422

    bad_corr = client.post(
        "/api/v1/fleet/vehicles",
        headers={**ORIGIN, "X-Correlation-ID": "bad header with spaces!"},
        json={"name": "Bus korelacja", "license_plate": "SYN COR1", "vehicle_length_m": 7.5},
    )
    assert bad_corr.status_code == 201
    ev = client.get(
        "/api/v1/audit/events",
        params={"vehicle_id": bad_corr.json()["id"], "entity_type": "vehicle"},
    ).json()["items"][0]
    assert ev["correlation_id"]
    assert " " not in ev["correlation_id"]
    assert ev["changes"]["vehicle_length_m"] == {"before": None, "after": 7.5}


def test_account_and_profile_audit_hooks_and_security_scope(logged_in, monkeypatch):
    from uuid import UUID

    app, client = logged_in
    from app.modules.auth import accounts as accounts_mod
    from app.modules.auth import profile as profile_mod
    from app.modules.auth.models import AccountStatus, User
    from app.modules.auth.service import password_hasher

    monkeypatch.setenv("SMTP_HOST", "smtp.mail.ovh.net")
    monkeypatch.setenv("SMTP_PORT", "465")
    monkeypatch.setenv("SMTP_USERNAME", "mailer@example.com")
    monkeypatch.setenv("SMTP_PASSWORD", "secret-pass")

    sent_links: list[str] = []
    monkeypatch.setattr(
        accounts_mod, "send_account_activation", lambda _s, _r, url: sent_links.append(url)
    )
    monkeypatch.setattr(
        profile_mod, "send_email_confirmation", lambda _s, _r, url: sent_links.append(url)
    )

    created = client.post(
        "/api/v1/admin/users",
        headers=ORIGIN,
        json={
            "username": "nowy_edytor",
            "email": "nowy.edytor@example.com",
            "first_name": "Anna",
            "last_name": "Nowak",
            "role": "editor",
        },
    )
    assert created.status_code == 201
    user_id = created.json()["id"]

    inv = client.post(
        f"/api/v1/admin/users/{user_id}/activation",
        headers=ORIGIN,
        json={"version": 1},
    )
    assert inv.status_code == 200
    act_token = sent_links[-1].split("token=")[-1]

    # Failed activation rollback must not write any audit event.
    bad_act = client.post(
        "/api/v1/auth/activation/confirm",
        headers=ORIGIN,
        json={"token": "invalid-token-0000000000000", "password": "StrongPassword123!"},
    )
    assert bad_act.status_code == 400

    ok_act = client.post(
        "/api/v1/auth/activation/confirm",
        headers=ORIGIN,
        json={"token": act_token, "password": "StrongPassword123!"},
    )
    assert ok_act.status_code == 200

    patched = client.patch(
        f"/api/v1/admin/users/{user_id}",
        headers=ORIGIN,
        json={"version": 2, "role": "viewer"},
    )
    assert patched.status_code == 200

    events_admin = client.get("/api/v1/audit/events").json()["items"]
    ops_for_user = [e["operation"] for e in events_admin if e["entity_id"] == user_id]
    for expected in (
        "auth.account_created",
        "auth.activation_sent",
        "auth.account_activated",
        "auth.account_updated",
        "auth.sessions_revoked",
    ):
        assert expected in ops_for_user

    # Ensure raw email and tokens never leak into any audit changes.
    serialized = str(events_admin)
    assert "nowy.edytor@example.com" not in serialized
    assert act_token not in serialized

    # Request + confirm email change as the activated viewer.
    with app.state.sessions() as s:
        viewer_user = s.get(User, UUID(user_id))
        assert viewer_user is not None and viewer_user.status == AccountStatus.ACTIVE
        viewer_user.password_hash = password_hasher.hash("StrongPassword123!")
        s.commit()

    viewer_client = type(client)(app)
    assert (
        viewer_client.post(
            "/api/v1/auth/login",
            headers=ORIGIN,
            json={"username": "nowy_edytor", "password": "StrongPassword123!"},
        ).status_code
        == 200
    )
    req_email = viewer_client.post(
        "/api/v1/auth/email/change/request",
        headers=ORIGIN,
        json={"current_password": "StrongPassword123!", "new_email": "zmiana@example.com"},
    )
    assert req_email.status_code == 200
    email_token = sent_links[-1].split("token=")[-1]
    conf_email = viewer_client.post(
        "/api/v1/auth/email/change/confirm",
        headers=ORIGIN,
        json={"token": email_token},
    )
    assert conf_email.status_code == 200

    viewer_events = viewer_client.get("/api/v1/audit/events").json()["items"]
    viewer_ops = [e["operation"] for e in viewer_events if e["entity_id"] == user_id]
    assert "auth.email_change_requested" in viewer_ops
    assert "auth.email_changed" in viewer_ops
    assert "zmiana@example.com" not in str(viewer_events)
    assert email_token not in str(viewer_events)

    # Non-admin viewer cannot see other users' security events.
    other_security = [
        e
        for e in viewer_events
        if e["entity_type"] in {"user_account", "user_session"} and e["entity_id"] != user_id
    ]
    assert other_security == []


def test_audit_records_all_nine_scrum68_fields_before_after_and_rollback(logged_in):
    _, client = logged_in
    created = client.post(
        "/api/v1/fleet/vehicles",
        headers=ORIGIN,
        json={"name": "Karta 68 Audyt", "license_plate": "SYN 68AUD"},
    )
    assert created.status_code == 201
    vid = created.json()["id"]

    updated = client.patch(
        f"/api/v1/fleet/vehicles/{vid}",
        headers=ORIGIN,
        json={
            "card_version": 1,
            "ownership_category": "Leasing",
            "leasing_buyout_on": "2029-05-01",
            "first_registration_on": "2023-03-10",
            "first_registration_pl_on": "2024-01-15",
            "engine_capacity_cc": 2998,
            "power_kw": 132,
            "curb_weight_kg": 2250,
            "payload_kg": 1250,
            "axles": 2,
        },
    )
    assert updated.status_code == 200

    events = client.get(
        "/api/v1/audit/events",
        params={"vehicle_id": vid, "entity_type": "vehicle"},
    ).json()["items"]
    upd_event = next(e for e in events if e["operation"] == "vehicle.updated")
    expected = {
        "ownership_category": {"before": None, "after": "Leasing"},
        "leasing_buyout_on": {"before": None, "after": "2029-05-01"},
        "first_registration_on": {"before": None, "after": "2023-03-10"},
        "first_registration_pl_on": {"before": None, "after": "2024-01-15"},
        "engine_capacity_cc": {"before": None, "after": 2998},
        "power_kw": {"before": None, "after": 132},
        "curb_weight_kg": {"before": None, "after": 2250},
        "payload_kg": {"before": None, "after": 1250},
        "axles": {"before": None, "after": 2},
    }
    for field, diff in expected.items():
        assert upd_event["changes"][field] == diff

    count_before_failed = len(events)
    # Conflict / validation failure MUST rollback without emitting a new audit event.
    conflict = client.patch(
        f"/api/v1/fleet/vehicles/{vid}",
        headers=ORIGIN,
        json={"card_version": 1, "axles": 3},
    )
    assert conflict.status_code == 409
    events_after = client.get(
        "/api/v1/audit/events",
        params={"vehicle_id": vid, "entity_type": "vehicle"},
    ).json()["items"]
    assert len(events_after) == count_before_failed
