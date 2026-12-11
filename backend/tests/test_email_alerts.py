"""SCRUM-73: alert email subscriptions, persistent outbox dedup, retries, and templates."""

from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from app.core.config import SmtpSettings
from app.integrations.mail.client import SmtpError
from app.modules.analytics.email_alerts import (
    AlertEmailOutbox,
    dispatch_pending_emails,
    enqueue_alert_email,
    invalidate_pending_for_alert,
    render_alert_email,
)
from app.modules.fleet.sync import account_key

ORIGIN = {"Origin": "http://127.0.0.1:5173"}


def _smtp() -> SmtpSettings:
    return SmtpSettings(
        username="smtp-user",
        password="synthetic-smtp-password",
        host="smtp-relay.brevo.com",
        port=465,
        from_address="kontakt@fleet-flow.pl",
    )


def test_subscription_crud_and_deduplicated_outbox_lifecycle(logged_in):
    app, client = logged_in

    created = client.post(
        "/api/v1/analytics/email-alerts/subscriptions",
        headers=ORIGIN,
        json={
            "recipient_email": "manager@example.com",
            "alert_types": ["daily_distance", "service_due"],
            "severities": ["urgent", "warning"],
            "frequency": "immediate_urgent",
        },
    )
    assert created.status_code == 201
    sub = created.json()
    assert sub["recipient_email"] == "manager@example.com"

    dup = client.post(
        "/api/v1/analytics/email-alerts/subscriptions",
        headers=ORIGIN,
        json={
            "recipient_email": "MANAGER@example.com",
            "alert_types": ["daily_distance"],
            "severities": ["urgent"],
            "frequency": "daily_digest",
        },
    )
    assert dup.status_code == 409

    alert_id = uuid4()
    source = account_key(app.state.settings.webfleet_account)
    now = datetime(2026, 12, 2, 10, 0, tzinfo=UTC)

    with app.state.sessions() as session:
        first, inserted1 = enqueue_alert_email(
            session,
            source_account=source,
            recipient_email="manager@example.com",
            alert_type="daily_distance",
            severity="urgent",
            period_key="2026-12-02",
            title="Przekroczony limit dzienny",
            summary="Pojazd GD 73001 przekroczył 500 km.",
            vehicle_label="Auto 1 (GD 73001)",
            app_url="https://fleet-flow.pl/#alerts",
            alert_id=alert_id,
            now=now,
        )
        second, inserted2 = enqueue_alert_email(
            session,
            source_account=source,
            recipient_email="manager@example.com",
            alert_type="daily_distance",
            severity="urgent",
            period_key="2026-12-02",
            title="Przekroczony limit dzienny",
            summary="Pojazd GD 73001 przekroczył 500 km.",
            vehicle_label="Auto 1 (GD 73001)",
            app_url="https://fleet-flow.pl/#alerts",
            alert_id=alert_id,
            now=now,
        )
        session.commit()
        assert inserted1 is True
        assert inserted2 is False
        assert first.id == second.id

        # Moving to 'todo' must NOT cancel pending reminders; 'done' cancels them.
        assert invalidate_pending_for_alert(session, alert_id, "todo", now=now) == 0
        assert invalidate_pending_for_alert(session, alert_id, "done", now=now) == 1
        session.commit()


def test_outbox_dispatch_retries_and_ambiguous_timeout_diagnostics(logged_in):
    app, _ = logged_in
    source = account_key(app.state.settings.webfleet_account)
    now = datetime(2026, 12, 2, 12, 0, tzinfo=UTC)

    with app.state.sessions() as session:
        enqueue_alert_email(
            session,
            source_account=source,
            recipient_email="ops@example.com",
            alert_type="service_due",
            severity="urgent",
            period_key="2026-12-02",
            title="Pilny serwis",
            summary="Wymiana oleju za 100 km",
            vehicle_label="Van 1",
            app_url="https://fleet-flow.pl/#alerts",
            alert_id=uuid4(),
            now=now,
        )
        session.commit()

        # First attempt fails transiently -> retry scheduled
        def fail_smtp(*_args):
            raise SmtpError("SMTP temp error")

        res1 = dispatch_pending_emails(session, _smtp(), now=now, sender_fn=fail_smtp)
        assert res1 == {"sent": 0, "retried": 1, "failed": 0, "uncertain": 0}

        # Second attempt times out ambiguously -> uncertain diagnostic state
        def timeout_smtp(*_args):
            raise TimeoutError("connection reset after DATA")

        res2 = dispatch_pending_emails(
            session, _smtp(), now=now + timedelta(minutes=10), sender_fn=timeout_smtp
        )
        assert res2 == {"sent": 0, "retried": 0, "failed": 0, "uncertain": 1}


def test_responsive_html_and_plain_text_templates_escape_input():
    subject, text_body, html_body = render_alert_email(
        title="Alert <script>x</script>",
        summary="Przekroczenie > 300 km",
        severity="urgent",
        vehicle_label="Auto & Bus",
        app_url="https://fleet-flow.pl/#alerts",
    )
    assert "Fleet-Flow" in subject
    assert "Fleet-Flow" in text_body
    assert "Fleet-Flow" in html_body
    assert "Zarządzaj subskrypcjami" in text_body
    assert "Zarządzaj subskrypcjami" in html_body
    assert "<script>" not in html_body
    assert "&lt;script&gt;" in html_body


def test_real_smtp_adapter_preserves_ambiguous_timeout_without_retry(logged_in, monkeypatch):
    import smtplib

    app, _ = logged_in
    source = account_key(app.state.settings.webfleet_account)
    now = datetime(2026, 12, 2, 13, 0, tzinfo=UTC)

    class FakeSMTP:
        def __init__(self, *_args, **_kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *_exc):
            return None

        def login(self, _u, _p):
            return None

        def send_message(self, *_args, **_kwargs):
            raise TimeoutError("timed out after DATA")

    monkeypatch.setattr(smtplib, "SMTP_SSL", FakeSMTP)

    with app.state.sessions() as session:
        enqueue_alert_email(
            session,
            source_account=source,
            recipient_email="ambiguous@example.com",
            alert_type="daily_distance",
            severity="urgent",
            period_key="2026-12-02",
            title="Timeout test",
            summary="Test niejednoznacznego wyniku SMTP",
            vehicle_label="Auto 1",
            app_url="https://fleet-flow.pl/#alerts",
            alert_id=uuid4(),
            now=now,
        )
        session.commit()
        res = dispatch_pending_emails(session, _smtp(), now=now)
        assert res == {"sent": 0, "retried": 0, "failed": 0, "uncertain": 1}


def test_subscription_version_conflict_and_disable_cancels_pending(logged_in):
    app, client = logged_in
    created = client.post(
        "/api/v1/analytics/email-alerts/subscriptions",
        headers=ORIGIN,
        json={
            "recipient_email": "ops-v@example.com",
            "alert_types": ["daily_distance"],
            "severities": ["urgent"],
            "frequency": "immediate_urgent",
        },
    ).json()

    source = account_key(app.state.settings.webfleet_account)
    with app.state.sessions() as session:
        enqueue_alert_email(
            session,
            source_account=source,
            recipient_email="ops-v@example.com",
            alert_type="daily_distance",
            severity="urgent",
            period_key="2026-12-03",
            title="Alert przed wyłączeniem",
            summary="Szczegóły",
            vehicle_label="Auto 2",
            app_url="/#alerts",
            alert_id=uuid4(),
            subscription_id=UUID(created["id"]),
        )
        session.commit()

    patched = client.patch(
        f"/api/v1/analytics/email-alerts/subscriptions/{created['id']}",
        headers=ORIGIN,
        json={"active": False, "version": 1},
    )
    assert patched.status_code == 200
    assert patched.json()["version"] == 2
    assert patched.json()["active"] is False

    stale = client.patch(
        f"/api/v1/analytics/email-alerts/subscriptions/{created['id']}",
        headers=ORIGIN,
        json={"active": True, "version": 1},
    )
    assert stale.status_code == 409
    assert stale.json()["error"]["code"] == "VERSION_CONFLICT"

    outbox = client.get("/api/v1/analytics/email-alerts/outbox").json()["items"]
    assert any(item["status"] == "cancelled" for item in outbox)


def test_private_alert_receipt_does_not_cancel_pending_email_reminders(logged_in):
    """SCRUM-206: private user read receipt must NOT cancel shared alert reminders."""
    from datetime import date
    from decimal import Decimal

    from app.core.models import Vehicle
    from app.modules.analytics.models import Alert, Rule

    app, client = logged_in
    source = account_key(app.state.settings.webfleet_account)
    now = datetime(2026, 12, 10, 10, 0, tzinfo=UTC)

    with app.state.sessions() as session:
        vehicle = Vehicle(
            source_account=source,
            external_uid="rcpt-v1",
            name="Auto Receipt",
            license_plate="GD 20601",
            active=True,
        )
        rule = Rule(
            source_account=source,
            threshold_km=Decimal("100.000"),
            active=True,
        )
        session.add_all([vehicle, rule])
        session.flush()
        alert = Alert(
            rule_id=rule.id,
            vehicle_id=vehicle.id,
            event_day=date(2026, 12, 10),
            occurred_at=now,
            distance_km=Decimal("150.000"),
            threshold_km=Decimal("100.000"),
            created_at=now,
        )
        session.add(alert)
        session.flush()
        outbox_item, inserted = enqueue_alert_email(
            session,
            source_account=source,
            recipient_email="ops-receipt@example.com",
            alert_type="daily_distance",
            severity="urgent",
            period_key="2026-12-10",
            title="Przekroczenie",
            summary="Szczegóły",
            vehicle_label="Auto Receipt",
            app_url="https://fleet-flow.pl/#alerts",
            alert_id=alert.id,
            now=now,
        )
        assert inserted is True
        alert_id = str(alert.id)
        outbox_id = outbox_item.id
        session.commit()

    resp = client.patch(
        f"/api/v1/analytics/alerts/{alert_id}/receipt",
        headers=ORIGIN,
        json={"read": True},
    )
    assert resp.status_code == 200
    assert resp.json()["read_at"] is not None

    with app.state.sessions() as session:
        refreshed = session.get(AlertEmailOutbox, outbox_id)
        assert refreshed is not None
        assert refreshed.status == "pending"


def test_resolve_alerts_url_daily_digest_schedule_and_commit_crash_safety(logged_in):
    """SCRUM-206: HTTPS URL resolution, daily_digest scheduling, and pre-SMTP durable claim."""
    from sqlalchemy.exc import OperationalError

    from app.modules.analytics.email_alerts import (
        AlertEmailSubscription,
        enqueue_for_active_subscriptions,
        next_daily_digest_at,
        resolve_alerts_url,
    )

    assert resolve_alerts_url("https://fleet-flow.pl/") == "https://fleet-flow.pl/#alerts"
    assert (
        resolve_alerts_url("", ("http://127.0.0.1:5173", "https://app.fleet-flow.pl"))
        == "https://app.fleet-flow.pl/#alerts"
    )
    assert resolve_alerts_url("", ("http://127.0.0.1:5173",)) == "/#alerts"

    app, _ = logged_in
    source = account_key(app.state.settings.webfleet_account)
    now = datetime(2026, 12, 10, 10, 0, tzinfo=UTC)
    expected_digest = next_daily_digest_at(now)
    assert expected_digest > now

    with app.state.sessions() as session:
        from app.modules.auth.models import User

        user_id = session.query(User.id).first()[0]
        sub = AlertEmailSubscription(
            source_account=source,
            recipient_email="digest@example.com",
            normalized_email="digest@example.com",
            alert_types="daily_distance",
            severities="urgent,warning",
            frequency="daily_digest",
            active=True,
            version=1,
            created_at=now,
            updated_at=now,
            updated_by=user_id,
        )
        session.add(sub)
        session.flush()
        count = enqueue_for_active_subscriptions(
            session,
            source_account=source,
            alert_id=uuid4(),
            alert_type="daily_distance",
            severity="warning",
            period_key="2026-12-10",
            title="Podsumowanie",
            summary="Przekroczenie 120 km",
            vehicle_label="Auto 1",
            app_url="https://fleet-flow.pl/#alerts",
            now=now,
        )
        assert count == 1
        # Second alert on the same day must aggregate into the SAME pending digest row.
        count2 = enqueue_for_active_subscriptions(
            session,
            source_account=source,
            alert_id=uuid4(),
            alert_type="daily_distance",
            severity="warning",
            period_key="2026-12-10",
            title="Podsumowanie",
            summary="Przekroczenie 180 km",
            vehicle_label="Auto 2",
            app_url="https://fleet-flow.pl/#alerts",
            now=now,
        )
        assert count2 == 0
        session.commit()
        digest_rows = (
            session.query(AlertEmailOutbox).filter_by(recipient_email="digest@example.com").all()
        )
        assert len(digest_rows) == 1
        digest_item = digest_rows[0]
        assert digest_item.next_attempt_at.replace(tzinfo=UTC) == expected_digest
        assert digest_item.period_key.startswith("digest:")
        assert "Auto 1" in digest_item.body_text and "Auto 2" in digest_item.body_text
        assert "Auto 1" in digest_item.body_html and "Auto 2" in digest_item.body_html

        # Simulate crash/DB error AFTER SMTP send completes: row stays durably 'uncertain'
        # so a subsequent dispatch pass will NOT send a duplicate email.
        crash_item, _ = enqueue_alert_email(
            session,
            source_account=source,
            recipient_email="crash@example.com",
            alert_type="daily_distance",
            severity="urgent",
            period_key="2026-12-10-crash",
            title="Crash test",
            summary="Test",
            vehicle_label="Auto 2",
            app_url="https://fleet-flow.pl/#alerts",
            now=now,
        )
        crash_id = crash_item.id
        session.commit()

        sent_calls = []
        original_commit = session.commit
        commit_counter = {"n": 0}

        def flaky_commit():
            commit_counter["n"] += 1
            if commit_counter["n"] == 2:
                raise OperationalError("COMMIT", {}, Exception("simulated disconnect after SMTP"))
            return original_commit()

        session.commit = flaky_commit
        try:
            res = dispatch_pending_emails(
                session,
                _smtp(),
                now=now,
                sender_fn=lambda *a: sent_calls.append(a[1]),
            )
        finally:
            session.commit = original_commit

        assert sent_calls == ["crash@example.com"]
        assert res["uncertain"] == 1
        assert res["sent"] == 0

        # Second dispatch pass must NOT resend the uncertain item.
        res2 = dispatch_pending_emails(
            session,
            _smtp(),
            now=now + timedelta(minutes=10),
            sender_fn=lambda *a: sent_calls.append(a[1]),
        )
        assert res2["sent"] == 0
        assert len(sent_calls) == 1
        final_row = session.get(AlertEmailOutbox, crash_id)
        assert final_row is not None
        assert final_row.status == "uncertain"
        assert final_row.diagnostic_code == "SMTP_DISPATCH_IN_PROGRESS"
