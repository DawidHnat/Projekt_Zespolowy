"""SCRUM-69: deadline cases for inspection/OC dates, shared states and private reads."""

from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import func, select

from app.core.models import Vehicle
from app.modules.analytics.deadlines import warsaw_today
from app.modules.analytics.email_alerts import AlertEmailOutbox, AlertEmailSubscription
from app.modules.analytics.models import DeadlineCase
from app.modules.audit.models import AuditEvent
from app.modules.auth.models import User
from app.modules.fleet.sync import account_key

ORIGIN = {"Origin": "http://127.0.0.1:5173"}
DEADLINES = "/api/v1/analytics/deadlines"


def today():
    return warsaw_today(datetime.now(UTC))


def add_vehicle(app, name, *, inspection=None, insurance=None, archived=False):
    source = account_key(app.state.settings.webfleet_account)
    with app.state.sessions() as session:
        vehicle = Vehicle(
            source_account=source,
            external_uid=f"synthetic-{name}",
            name=name,
            license_plate=f"SYN {name[-2:].upper()}",
            inspection_due_on=inspection,
            insurance_due_on=insurance,
            archived=archived,
            archived_at=datetime.now(UTC) if archived else None,
        )
        session.add(vehicle)
        session.commit()
        return str(vehicle.id)


def by_vehicle(items, vehicle_id, kind):
    return next(i for i in items if i["vehicle"]["id"] == vehicle_id and i["kind"] == kind)


def test_cases_follow_thresholds_and_are_not_duplicated(logged_in):
    app, client = logged_in
    day = today()
    soon = add_vehicle(
        app, "Auto A1", inspection=day + timedelta(days=5), insurance=day + timedelta(days=20)
    )
    late = add_vehicle(app, "Auto B2", inspection=day - timedelta(days=2), insurance=day)
    add_vehicle(app, "Auto C3", inspection=day + timedelta(days=40))
    add_vehicle(app, "Auto D4", inspection=day + timedelta(days=3), archived=True)
    add_vehicle(app, "Auto E5")

    first = client.get(DEADLINES).json()
    assert first["thresholds"] == {
        "inspection_urgent_days": 7,
        "insurance_urgent_days": 14,
        "soon_days": 30,
    }
    assert first["total"] == 4
    assert by_vehicle(first["items"], soon, "inspection")["urgency"] == "urgent"
    # OC is urgent only within 14 days; 20 days is the warning window.
    assert by_vehicle(first["items"], soon, "insurance")["urgency"] == "soon"
    assert by_vehicle(first["items"], late, "inspection")["urgency"] == "overdue"
    assert by_vehicle(first["items"], late, "insurance")["urgency"] == "today"
    # Default order: nearest deadline first.
    assert [item["due_on"] for item in first["items"]] == sorted(
        i["due_on"] for i in first["items"]
    )
    assert first["summary"]["open"] == 4
    assert first["summary"]["overdue"] == 1
    assert first["summary"]["urgent"] == 2
    assert first["summary"]["most_urgent"]["vehicle"]["id"] == late
    # Missing dates are an explicit gap, not a case (C3 has no OC, E5 has neither;
    # the archived D4 is not counted).
    assert first["missing_dates"]["inspection"] == 1
    assert first["missing_dates"]["insurance"] == 2

    second = client.get(DEADLINES).json()
    assert second["total"] == 4
    with app.state.sessions() as session:
        assert session.scalar(select(func.count()).select_from(DeadlineCase)) == 4

    filtered = client.get(DEADLINES, params={"kind": "insurance", "urgency": "today"}).json()
    assert [i["vehicle"]["id"] for i in filtered["items"]] == [late]
    # Counters cover the open cases of the same filters (kind and urgency), on all pages.
    assert filtered["summary"]["open"] == 1
    searched = client.get(DEADLINES, params={"q": "b2", "page_size": 1}).json()
    assert searched["total"] == 2 and len(searched["items"]) == 1


def test_states_need_reasons_keep_overdue_info_and_respect_versions(logged_in):
    app, client = logged_in
    day = today()
    vehicle = add_vehicle(app, "Auto A1", inspection=day - timedelta(days=3))
    item = client.get(DEADLINES).json()["items"][0]
    path = f"{DEADLINES}/{item['id']}"

    todo = client.patch(path, headers=ORIGIN, json={"state": "todo", "version": item["version"]})
    assert todo.status_code == 200 and todo.json()["state"] == "todo"
    summary = client.get(DEADLINES).json()["summary"]
    assert summary["open"] == 1 and summary["todo"] == 1 and summary["overdue"] == 1

    stale = client.patch(path, headers=ORIGIN, json={"state": "open", "version": item["version"]})
    assert stale.status_code == 409 and stale.json()["error"]["code"] == "VERSION_CONFLICT"
    no_reason = client.patch(path, headers=ORIGIN, json={"state": "done", "version": 2})
    assert no_reason.status_code == 422
    assert no_reason.json()["error"]["code"] == "REASON_REQUIRED"

    done = client.patch(
        path,
        headers=ORIGIN,
        json={"state": "done", "version": 2, "reason": "Badanie umówione, czekamy na wynik"},
    )
    assert done.status_code == 200
    body = done.json()
    # Handling without a new date keeps the overdue information and the old date.
    assert body["resolution"] == "handled" and body["urgency"] == "overdue"
    assert body["current_due_on"] == body["due_on"]
    assert client.get(DEADLINES).json()["total"] == 0
    assert client.get(DEADLINES, params={"state": "done"}).json()["total"] == 1
    # A recomputation does not raise the same cycle again.
    assert client.get(DEADLINES, params={"state": "all"}).json()["total"] == 1

    restored = client.patch(path, headers=ORIGIN, json={"state": "open", "version": 3})
    assert restored.status_code == 200 and restored.json()["reason"] is None
    closed = client.patch(
        path,
        headers=ORIGIN,
        json={"state": "closed", "version": 4, "reason": "Pojazd sprzedany"},
    )
    assert closed.status_code == 200 and closed.json()["reason"] == "Pojazd sprzedany"
    assert client.get(DEADLINES, params={"state": "all"}).json()["total"] == 1
    with app.state.sessions() as session:
        operations = session.scalars(
            select(AuditEvent.operation).where(AuditEvent.entity_type == "deadline_case")
        ).all()
        assert operations.count("deadline_case.state_changed") == 4
        assert "deadline_case.created" in operations
    assert vehicle


def test_changing_the_card_date_resolves_or_raises_cases(logged_in):
    app, client = logged_in
    day = today()
    vehicle = add_vehicle(app, "Auto A1", insurance=day + timedelta(days=2))
    old = client.get(DEADLINES).json()["items"][0]
    docs = f"/api/v1/fleet/vehicles/{vehicle}/documents"

    def set_date(value):
        version = client.get(docs).json()["card_version"]
        response = client.patch(
            f"{docs}/dates",
            headers=ORIGIN,
            json={"insurance_due_on": value, "card_version": version},
        )
        assert response.status_code == 200

    # Still inside the warning window: the old case is done, the new date has its own case.
    set_date((day + timedelta(days=10)).isoformat())
    cases = client.get(DEADLINES, params={"state": "all"}).json()["items"]
    previous = next(i for i in cases if i["id"] == old["id"])
    assert previous["state"] == "done" and previous["resolution"] == "date_changed"
    assert previous["new_due_on"] == (day + timedelta(days=10)).isoformat()
    assert previous["updated_by"] == "Osoba testowa"
    assert (
        client.get(DEADLINES).json()["items"][0]["due_on"] == (day + timedelta(days=10)).isoformat()
    )

    # Outside the window: nothing stays open.
    set_date((day + timedelta(days=200)).isoformat())
    assert client.get(DEADLINES).json()["total"] == 0
    # Moving the date back reopens that cycle instead of duplicating it.
    set_date((day + timedelta(days=2)).isoformat())
    active = client.get(DEADLINES).json()["items"]
    assert [i["id"] for i in active] == [old["id"]]
    assert (
        client.patch(
            f"{DEADLINES}/{old['id']}",
            headers=ORIGIN,
            json={"state": "open", "version": active[0]["version"]},
        ).status_code
        == 409
    )

    # A case resolved by an earlier date cannot be restored as if it were current.
    stale = next(
        i
        for i in client.get(DEADLINES, params={"state": "done"}).json()["items"]
        if i["resolution"] == "date_changed"
    )
    outdated = client.patch(
        f"{DEADLINES}/{stale['id']}",
        headers=ORIGIN,
        json={"state": "open", "version": stale["version"]},
    )
    assert outdated.status_code == 409 and outdated.json()["error"]["code"] == "CASE_OUTDATED"
    # Clearing the date keeps the case open: a missing date is not a handled deadline.
    set_date(None)
    assert client.get(DEADLINES).json()["total"] == 1


def test_reads_are_private_and_viewers_cannot_change_state(logged_in):
    app, client = logged_in
    add_vehicle(app, "Auto A1", inspection=today() + timedelta(days=1))
    with app.state.sessions() as session:
        viewer = User(
            username="viewer-69",
            display_name="Widz",
            role="viewer",
            password_hash="unused-synthetic",
        )
        session.add(viewer)
        session.commit()
        viewer_id = viewer.id
    item = client.get(DEADLINES).json()["items"][0]
    receipt = f"{DEADLINES}/{item['id']}/receipt"
    assert client.patch(receipt, json={"read": True}).status_code == 403
    assert client.patch(receipt, headers=ORIGIN, json={"read": True}).json()["read_at"]
    assert client.get(DEADLINES, params={"read": True}).json()["total"] == 1

    from app.modules.auth.service import current_user

    def as_viewer():
        with app.state.sessions() as session:
            return session.get(User, viewer_id)

    app.dependency_overrides[current_user] = as_viewer
    try:
        assert client.get(DEADLINES, params={"read": False}).json()["total"] == 1
        denied = client.patch(
            f"{DEADLINES}/{item['id']}",
            headers=ORIGIN,
            json={"state": "todo", "version": item["version"]},
        )
        assert denied.status_code == 403
        assert client.patch(receipt, headers=ORIGIN, json={"read": True}).status_code == 200
    finally:
        app.dependency_overrides.clear()
    assert client.get(DEADLINES).json()["items"][0]["state"] == "open"


def test_new_case_is_queued_for_document_expiry_subscribers(logged_in):
    app, client = logged_in
    source = account_key(app.state.settings.webfleet_account)
    with app.state.sessions() as session:
        admin = session.scalar(select(User).where(User.username == "test-user"))
        now = datetime.now(UTC)
        session.add(
            AlertEmailSubscription(
                source_account=source,
                recipient_email="flota@example.test",
                normalized_email="flota@example.test",
                alert_types="document_expiry",
                severities="urgent,warning",
                frequency="daily_digest",
                active=True,
                version=1,
                created_at=now,
                updated_at=now,
                updated_by=admin.id,
            )
        )
        session.commit()
    add_vehicle(app, "Auto A1", inspection=today() + timedelta(days=4))
    item = client.get(DEADLINES).json()["items"][0]
    client.get(DEADLINES)
    with app.state.sessions() as session:
        queued = session.scalars(
            select(AlertEmailOutbox).where(AlertEmailOutbox.alert_id == UUID(item["id"]))
        ).all()
        assert [(q.alert_type, q.severity, q.status) for q in queued] == [
            ("document_expiry", "urgent", "pending")
        ]
    client.patch(
        f"{DEADLINES}/{item['id']}",
        headers=ORIGIN,
        json={"state": "closed", "version": item["version"], "reason": "Duplikat"},
    )
    with app.state.sessions() as session:
        assert (
            session.scalar(
                select(AlertEmailOutbox.status).where(AlertEmailOutbox.alert_id == UUID(item["id"]))
            )
            == "cancelled"
        )


def test_alert_tiles_are_a_validated_account_preference(logged_in):
    _, client = logged_in
    path = "/api/v1/preferences/alerts"
    assert client.get(path).json()["value"] is None
    saved = client.put(
        path,
        headers=ORIGIN,
        json={"version": 0, "value": {"hiddenTiles": ["todo"], "ring": "urgency"}},
    )
    assert saved.status_code == 200 and saved.json()["version"] == 1
    for bad in (
        {"hiddenTiles": ["unknown"], "ring": "kind"},
        {"hiddenTiles": ["todo", "todo"], "ring": "kind"},
        {"hiddenTiles": [], "ring": "pie"},
        {"hiddenTiles": []},
    ):
        response = client.put(path, headers=ORIGIN, json={"version": 1, "value": bad})
        assert response.status_code == 422
    assert client.get(path).json()["value"] == {"hiddenTiles": ["todo"], "ring": "urgency"}


def test_escalation_and_reopening_notify_again_and_the_worker_pass_needs_no_visit(logged_in):
    from app.modules.analytics.deadlines import evaluate_deadlines_once

    app, client = logged_in
    source = account_key(app.state.settings.webfleet_account)
    with app.state.sessions() as session:
        admin = session.scalar(select(User).where(User.username == "test-user"))
        now = datetime.now(UTC)
        session.add(
            AlertEmailSubscription(
                source_account=source,
                recipient_email="flota@example.test",
                normalized_email="flota@example.test",
                alert_types="document_expiry",
                severities="urgent,warning",
                frequency="daily_digest",
                active=True,
                version=1,
                created_at=now,
                updated_at=now,
                updated_by=admin.id,
            )
        )
        session.commit()
    due = today() + timedelta(days=20)
    vehicle = add_vehicle(app, "Auto A1", insurance=due)

    def queued():
        with app.state.sessions() as session:
            return sorted(session.scalars(select(AlertEmailOutbox.severity)).all())

    # Nobody opens the page: the worker pass raises the case (20 days: warning for OC).
    engine = app.state.engine
    evaluate_deadlines_once(engine, source)
    assert queued() == ["warning"]
    evaluate_deadlines_once(engine, source)
    assert queued() == ["warning"]
    # Ten days later OC is inside the 14-day urgent window: one more, urgent message.
    later = datetime.now(UTC) + timedelta(days=10)
    evaluate_deadlines_once(engine, source, now=later)
    evaluate_deadlines_once(engine, source, now=later)
    assert queued() == ["urgent", "warning"]

    # Date moved away and back: the reopened cycle notifies again.
    docs = f"/api/v1/fleet/vehicles/{vehicle}/documents"
    for value in ((today() + timedelta(days=200)).isoformat(), due.isoformat()):
        version = client.get(docs).json()["card_version"]
        assert (
            client.patch(
                f"{docs}/dates",
                headers=ORIGIN,
                json={"insurance_due_on": value, "card_version": version},
            ).status_code
            == 200
        )
    assert len(queued()) == 3
    with app.state.sessions() as session:
        assert session.scalar(select(func.count()).select_from(DeadlineCase)) == 1


def test_review_fixes_link_source_final_resolution_and_archived_escalation(logged_in):
    """Review of #290: cases move on link-source, date_changed is final, archive is quiet."""
    app, client = logged_in
    day = today()
    due = day + timedelta(days=2)
    source_id = add_vehicle(app, "Zrodlo LS", insurance=due, inspection=day + timedelta(days=5))
    items = client.get(DEADLINES).json()["items"]
    source_case = by_vehicle(items, source_id, "insurance")
    assert (
        client.patch(
            f"{DEADLINES}/{source_case['id']}/receipt", headers=ORIGIN, json={"read": True}
        ).status_code
        == 200
    )
    # A manual card created with the same near date gets its case right away (P3).
    created = client.post(
        "/api/v1/fleet/vehicles",
        headers=ORIGIN,
        json={
            "name": "Reczny LS",
            "license_plate": "SYN LS",
            "insurance_due_on": due.isoformat(),
            "allow_source_duplicate": True,
        },
    )
    assert created.status_code == 201, created.text
    manual_id = created.json()["id"]
    with app.state.sessions() as session:
        assert (
            session.scalar(
                select(func.count())
                .select_from(DeadlineCase)
                .where(DeadlineCase.vehicle_id == UUID(manual_id))
            )
            == 1
        )

    linked = client.post(
        f"/api/v1/fleet/vehicles/{manual_id}/link-source",
        headers=ORIGIN,
        json={"source_vehicle_id": source_id, "card_version": created.json()["card_version"]},
    )
    assert linked.status_code == 200, linked.text
    items = client.get(DEADLINES).json()["items"]
    assert {i["vehicle"]["id"] for i in items} == {manual_id}
    # One case per cycle: the colliding insurance case is merged, inspection moved.
    assert sorted(i["kind"] for i in items) == ["inspection", "insurance"]
    assert by_vehicle(items, manual_id, "insurance")["read_at"] is not None
    with app.state.sessions() as session:
        assert session.get(Vehicle, UUID(source_id)) is None
        assert session.get(DeadlineCase, UUID(source_case["id"])) is None

    # A case resolved by a new date cannot be closed by hand (its history stays).
    insurance = by_vehicle(items, manual_id, "insurance")
    version = client.get(f"/api/v1/fleet/vehicles/{manual_id}/documents").json()["card_version"]
    moved = client.patch(
        f"/api/v1/fleet/vehicles/{manual_id}/documents/dates",
        headers=ORIGIN,
        json={"insurance_due_on": (day + timedelta(days=9)).isoformat(), "card_version": version},
    )
    assert moved.status_code == 200
    resolved = next(
        i
        for i in client.get(DEADLINES, params={"state": "done"}).json()["items"]
        if i["id"] == insurance["id"]
    )
    closed = client.patch(
        f"{DEADLINES}/{resolved['id']}",
        headers=ORIGIN,
        json={"state": "closed", "reason": "Nadpisanie", "version": resolved["version"]},
    )
    assert closed.status_code == 409 and closed.json()["error"]["code"] == "CASE_OUTDATED"

    # An archived vehicle does not escalate warning -> urgent nor queue a message.
    quiet = add_vehicle(app, "Archiwum AR", inspection=day + timedelta(days=3))
    with app.state.sessions() as session:
        session.add(
            DeadlineCase(
                source_account=account_key(app.state.settings.webfleet_account),
                vehicle_id=UUID(quiet),
                kind="inspection",
                due_on=day + timedelta(days=3),
                state="open",
                notified_severity="warning",
                created_at=datetime.now(UTC),
                updated_at=datetime.now(UTC),
                version=1,
            )
        )
        vehicle = session.get(Vehicle, UUID(quiet))
        vehicle.archived = True
        vehicle.archived_at = datetime.now(UTC)
        session.commit()
    client.get(DEADLINES, params={"state": "all"})
    with app.state.sessions() as session:
        case = session.scalar(select(DeadlineCase).where(DeadlineCase.vehicle_id == UUID(quiet)))
        assert case.notified_severity == "warning"
        assert (
            session.scalar(
                select(func.count())
                .select_from(AlertEmailOutbox)
                .where(AlertEmailOutbox.alert_id == case.id)
            )
            == 0
        )


def test_worker_pass_reads_the_current_card_date_not_a_stale_object(logged_in):
    """Review of #290: a date changed after the vehicle was loaded keeps only its new case."""
    from app.modules.analytics.deadlines import sync_source_cases

    app, client = logged_in
    day = today()
    first, second = day + timedelta(days=5), day + timedelta(days=10)
    vehicle_id = add_vehicle(app, "Przeplot PR", inspection=first)
    assert client.get(DEADLINES).json()["total"] == 1
    source = account_key(app.state.settings.webfleet_account)
    with app.state.sessions(expire_on_commit=False) as worker:
        # The worker holds the card with the old date A in its identity map...
        stale = worker.get(Vehicle, UUID(vehicle_id))
        assert stale.inspection_due_on == first
        worker.commit()
        docs = f"/api/v1/fleet/vehicles/{vehicle_id}/documents"
        version = client.get(docs).json()["card_version"]
        # ...while another request moves it to B.
        changed = client.patch(
            f"{docs}/dates",
            headers=ORIGIN,
            json={"inspection_due_on": second.isoformat(), "card_version": version},
        )
        assert changed.status_code == 200
        sync_source_cases(worker, source, now=datetime.now(UTC))
        worker.commit()
        del stale
    # Checked in the database, before any read would re-sync the cases again.
    with app.state.sessions() as session:
        active = session.scalars(
            select(DeadlineCase.due_on).where(
                DeadlineCase.vehicle_id == UUID(vehicle_id),
                DeadlineCase.state.in_(("open", "todo")),
            )
        ).all()
    assert active == [second]


def test_state_change_refreshes_a_case_loaded_before_its_lock(logged_in):
    """Review of #290: a stale version cannot overwrite a date_changed resolution."""
    from app.core.errors import ApiError
    from app.modules.analytics.deadlines import DeadlineStateBody, change_state, find_case

    app, client = logged_in
    day = today()
    vehicle_id = add_vehicle(app, "Wersja WS", insurance=day + timedelta(days=4))
    case = client.get(DEADLINES).json()["items"][0]
    source = account_key(app.state.settings.webfleet_account)
    with app.state.sessions(expire_on_commit=False) as first:
        # The first request has read the case (version 1) before taking the lock...
        stale = find_case(first, source, UUID(case["id"]))
        assert stale.version == 1
        user = first.scalar(select(User).where(User.username == "test-user"))
        first.commit()
        # ...while a second request changes the card date and resolves the case.
        docs = f"/api/v1/fleet/vehicles/{vehicle_id}/documents"
        version = client.get(docs).json()["card_version"]
        moved = client.patch(
            f"{docs}/dates",
            headers=ORIGIN,
            json={
                "insurance_due_on": (day + timedelta(days=12)).isoformat(),
                "card_version": version,
            },
        )
        assert moved.status_code == 200
        try:
            change_state(
                first,
                source,
                UUID(case["id"]),
                DeadlineStateBody(state="done", reason="Obsłużone", version=1),
                user,
                now=datetime.now(UTC),
            )
            raise AssertionError("A stale version must be rejected")
        except ApiError as error:
            assert error.status == 409 and error.code == "VERSION_CONFLICT"
        first.rollback()
        del stale
    with app.state.sessions() as session:
        stored = session.get(DeadlineCase, UUID(case["id"]))
        assert stored.resolution == "date_changed" and stored.version == 2


def test_review_counters_follow_filters_and_a_cleared_date_does_not_escalate(logged_in):
    """Review of #290: tiles count the filtered open cases; no reminder without a date."""
    from app.modules.analytics.deadlines import sync_source_cases

    app, client = logged_in
    day = today()
    late = add_vehicle(app, "Licznik LA", inspection=day - timedelta(days=2))
    soon = add_vehicle(app, "Licznik SO", insurance=day + timedelta(days=20))
    everything = client.get(DEADLINES).json()["summary"]
    assert everything["open"] == 2 and everything["overdue"] == 1
    overdue = client.get(DEADLINES, params={"urgency": "overdue"}).json()["summary"]
    assert overdue["open"] == 1 and overdue["overdue"] == 1
    one = by_vehicle(client.get(DEADLINES).json()["items"], late, "inspection")
    client.patch(f"{DEADLINES}/{one['id']}/receipt", headers=ORIGIN, json={"read": True})
    unread = client.get(DEADLINES, params={"read": "false"}).json()["summary"]
    assert unread["open"] == 1 and unread["overdue"] == 0

    # The insurance date of "soon" is cleared while its case is a warning...
    docs = f"/api/v1/fleet/vehicles/{soon}/documents"
    version = client.get(docs).json()["card_version"]
    cleared = client.patch(
        f"{docs}/dates",
        headers=ORIGIN,
        json={"insurance_due_on": None, "card_version": version},
    )
    assert cleared.status_code == 200
    source = account_key(app.state.settings.webfleet_account)
    with app.state.sessions() as session:
        case = session.scalar(select(DeadlineCase).where(DeadlineCase.vehicle_id == UUID(soon)))
        assert case.state == "open" and case.notified_severity == "warning"
        # ...and later the old date would be urgent: no new reminder is queued.
        sync_source_cases(session, source, now=datetime.now(UTC) + timedelta(days=10))
        session.commit()
        case = session.scalar(select(DeadlineCase).where(DeadlineCase.vehicle_id == UUID(soon)))
        assert case.notified_severity == "warning"
