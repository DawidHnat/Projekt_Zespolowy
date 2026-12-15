"""SCRUM-73: Alert email subscriptions, persistent deduplicated outbox, and Fleet-Flow templates."""

from __future__ import annotations

import hashlib
import html
import logging
from datetime import UTC, datetime, time, timedelta
from typing import Annotated, Literal
from urllib.parse import urlsplit
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

from email_validator import EmailNotValidError, validate_email
from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    select,
)
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Mapped, Session, mapped_column

from app.core.config import SmtpSettings
from app.core.database import get_session
from app.core.errors import ApiError
from app.core.models import Base
from app.integrations.mail.client import SmtpAmbiguousError, SmtpError, send_alert_email
from app.modules.auth.models import User
from app.modules.auth.service import current_user, editor, now_utc
from app.modules.fleet.service import timestamp
from app.modules.fleet.sync import account_key

ALLOWED_ALERT_TYPES = ("daily_distance", "service_due", "document_expiry")
ALLOWED_SEVERITIES = ("urgent", "warning", "info")
EmailFrequency = Literal["immediate_urgent", "daily_digest"]
AlertWorkflowState = Literal["open", "todo", "done", "closed", "stale"]


class AlertEmailSubscription(Base):
    __tablename__ = "alert_email_subscriptions"
    __table_args__ = (
        UniqueConstraint(
            "source_account", "normalized_email", name="uq_alert_email_sub_account_email"
        ),
        CheckConstraint(
            "frequency IN ('immediate_urgent', 'daily_digest')",
            name="ck_alert_email_sub_frequency",
        ),
        CheckConstraint("version >= 1", name="ck_alert_email_sub_version"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    source_account: Mapped[str] = mapped_column(String(64))
    recipient_email: Mapped[str] = mapped_column(String(254))
    normalized_email: Mapped[str] = mapped_column(String(254))
    alert_types: Mapped[str] = mapped_column(String(200))
    severities: Mapped[str] = mapped_column(String(100))
    frequency: Mapped[str] = mapped_column(String(32))
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    version: Mapped[int] = mapped_column(Integer, default=1)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    updated_by: Mapped[UUID] = mapped_column(ForeignKey("users.id"))


class AlertEmailOutbox(Base):
    __tablename__ = "alert_email_outbox"
    __table_args__ = (
        UniqueConstraint("dedup_key", name="uq_alert_email_outbox_dedup"),
        CheckConstraint(
            "status IN ('pending', 'sent', 'failed', 'cancelled', 'uncertain')",
            name="ck_alert_email_outbox_status",
        ),
        Index("ix_alert_email_outbox_status_next", "status", "next_attempt_at"),
        Index("ix_alert_email_outbox_alert_status", "alert_id", "status"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    source_account: Mapped[str] = mapped_column(String(64))
    subscription_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("alert_email_subscriptions.id", ondelete="SET NULL")
    )
    alert_id: Mapped[UUID | None] = mapped_column(nullable=True)
    recipient_email: Mapped[str] = mapped_column(String(254))
    alert_type: Mapped[str] = mapped_column(String(40))
    severity: Mapped[str] = mapped_column(String(20))
    period_key: Mapped[str] = mapped_column(String(40))
    dedup_key: Mapped[str] = mapped_column(String(64))
    subject: Mapped[str] = mapped_column(String(200))
    body_text: Mapped[str] = mapped_column(Text)
    body_html: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20), default="pending")
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    max_attempts: Mapped[int] = mapped_column(Integer, default=3)
    next_attempt_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    diagnostic_code: Mapped[str | None] = mapped_column(String(80))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


def make_dedup_key(
    source_account: str,
    alert_id: UUID | None,
    recipient_email: str,
    alert_type: str,
    period_key: str,
) -> str:
    raw = "|".join(
        [
            source_account,
            str(alert_id or "digest"),
            recipient_email.strip().lower(),
            alert_type.strip().lower(),
            period_key.strip(),
        ]
    )
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def render_alert_email(
    *,
    title: str,
    summary: str,
    severity: str,
    vehicle_label: str,
    app_url: str,
    due_label: str | None = None,
    generated_at: datetime | None = None,
) -> tuple[str, str, str]:
    subject = f"Fleet-Flow [{severity.upper()}] — {title}"[:200]
    generated = timestamp(generated_at or now_utc()) or ""
    due_text = f"Termin / okres: {due_label}\n" if due_label else ""
    text_body = (
        f"Fleet-Flow — powiadomienie alertowe\n\n"
        f"Sprawa: {title}\n"
        f"Poziom: {severity}\n"
        f"Pojazd: {vehicle_label}\n"
        f"{due_text}"
        f"Wygenerowano: {generated}\n"
        f"Szczegóły: {summary}\n\n"
        f"Otwórz w aplikacji: {app_url}\n\n"
        f"Zarządzaj subskrypcjami powiadomień w ustawieniach Fleet-Flow.\n"
    )
    safe_title = html.escape(title)
    safe_summary = html.escape(summary)
    safe_severity = html.escape(severity)
    safe_vehicle = html.escape(vehicle_label)
    safe_url = html.escape(app_url, quote=True)
    safe_generated = html.escape(generated)
    due_html = f"<br><strong>Termin / okres:</strong> {html.escape(due_label)}" if due_label else ""
    html_body = (
        "<!doctype html><html lang='pl'><body style='margin:0;padding:16px;"
        "font-family:Inter,Arial,sans-serif;background:#f4f6f9;color:#111827;'>"
        "<table role='presentation' width='100%' style='max-width:560px;margin:0 auto;"
        "background:#ffffff;border-radius:12px;border:1px solid #e5e7eb;padding:20px;'>"
        "<tr><td><p style='margin:0 0 8px;font-size:12px;letter-spacing:0.08em;"
        "text-transform:uppercase;color:#4b5563;'>Fleet-Flow · Centrum alertów</p>"
        f"<h1 style='margin:0 0 12px;font-size:18px;'>{safe_title}</h1>"
        f"<p style='margin:0 0 8px;'><strong>Poziom:</strong> {safe_severity}<br>"
        f"<strong>Pojazd:</strong> {safe_vehicle}{due_html}<br>"
        f"<strong>Wygenerowano:</strong> {safe_generated}</p>"
        f"<p style='margin:0 0 16px;'>{safe_summary}</p>"
        f"<p style='margin:0 0 16px;'><a href='{safe_url}' style='display:inline-block;"
        "padding:10px 16px;background:#111827;color:#ffffff;text-decoration:none;"
        "border-radius:8px;'>Otwórz w Fleet-Flow</a></p>"
        "<p style='margin:0;font-size:12px;color:#6b7280;'>"
        "Zarządzaj subskrypcjami powiadomień w ustawieniach Fleet-Flow.</p>"
        "</td></tr></table></body></html>"
    )
    return subject, text_body, html_body


DEFAULT_DIGEST_HOUR_WARSAW = 7
WARSAW_TZ = ZoneInfo("Europe/Warsaw")
logger = logging.getLogger("fleet_flow.analytics.email_alerts")


def resolve_alerts_url(
    public_app_url: str | None = None,
    origins: tuple[str, ...] = (),
) -> str:
    """Return an absolute HTTPS alerts link when configured, else relative fallback."""
    candidate = (public_app_url or "").strip().rstrip("/")
    if candidate:
        parsed = urlsplit(candidate)
        if parsed.scheme == "https" and parsed.hostname:
            return f"{candidate}/#alerts"
    for origin in origins:
        cleaned = origin.strip().rstrip("/")
        parsed = urlsplit(cleaned)
        if parsed.scheme == "https" and parsed.hostname:
            return f"{cleaned}/#alerts"
    return "/#alerts"


def next_daily_digest_at(
    now: datetime, *, hour_warsaw: int = DEFAULT_DIGEST_HOUR_WARSAW
) -> datetime:
    """Compute the next scheduled Europe/Warsaw daily digest timestamp in UTC."""
    local_now = now.astimezone(WARSAW_TZ)
    target_local = datetime.combine(local_now.date(), time(hour_warsaw, 0), tzinfo=WARSAW_TZ)
    if local_now >= target_local:
        target_local = datetime.combine(
            local_now.date() + timedelta(days=1), time(hour_warsaw, 0), tzinfo=WARSAW_TZ
        )
    return target_local.astimezone(UTC)


def enqueue_for_active_subscriptions(
    session: Session,
    *,
    source_account: str,
    alert_id: UUID | None,
    alert_type: str,
    severity: str,
    period_key: str,
    title: str,
    summary: str,
    vehicle_label: str,
    app_url: str,
    due_label: str | None = None,
    now: datetime | None = None,
) -> int:
    current = now or now_utc()
    subs = session.scalars(
        select(AlertEmailSubscription).where(
            AlertEmailSubscription.source_account == source_account,
            AlertEmailSubscription.active.is_(True),
        )
    ).all()
    inserted_count = 0
    for sub in subs:
        types = {t.strip() for t in sub.alert_types.split(",") if t.strip()}
        sevs = {s.strip() for s in sub.severities.split(",") if s.strip()}
        if alert_type not in types or severity not in sevs:
            continue
        if sub.frequency == "immediate_urgent" and severity != "urgent":
            continue
        if sub.frequency == "daily_digest" and alert_type != "document_expiry":
            scheduled_at = next_daily_digest_at(current)
            digest_day = scheduled_at.astimezone(WARSAW_TZ).date().isoformat()
            effective_period = f"digest:{digest_day}"
            _, inserted = enqueue_daily_digest_item(
                session,
                source_account=source_account,
                recipient_email=sub.recipient_email,
                alert_type=alert_type,
                severity=severity,
                period_key=effective_period,
                title=title,
                summary=summary,
                vehicle_label=vehicle_label,
                app_url=app_url,
                subscription_id=sub.id,
                due_label=due_label,
                now=current,
                next_attempt_at=scheduled_at,
            )
            if inserted:
                inserted_count += 1
            continue
        scheduled_at = next_daily_digest_at(current) if sub.frequency == "daily_digest" else current
        _, inserted = enqueue_alert_email(
            session,
            source_account=source_account,
            recipient_email=sub.recipient_email,
            alert_type=alert_type,
            severity=severity,
            period_key=period_key,
            title=title,
            summary=summary,
            vehicle_label=vehicle_label,
            app_url=app_url,
            alert_id=alert_id,
            subscription_id=sub.id,
            due_label=due_label,
            now=current,
            next_attempt_at=scheduled_at,
        )
        if inserted:
            inserted_count += 1
    return inserted_count


def enqueue_daily_digest_item(
    session: Session,
    *,
    source_account: str,
    recipient_email: str,
    alert_type: str,
    severity: str,
    period_key: str,
    title: str,
    summary: str,
    vehicle_label: str,
    app_url: str,
    subscription_id: UUID | None = None,
    due_label: str | None = None,
    now: datetime | None = None,
    next_attempt_at: datetime | None = None,
) -> tuple[AlertEmailOutbox, bool]:
    """Aggregate alerts for a daily_digest recipient/day into one pending outbox email."""
    current = now or now_utc()
    dedup = make_dedup_key(source_account, None, recipient_email, alert_type, period_key)
    existing = session.scalar(select(AlertEmailOutbox).where(AlertEmailOutbox.dedup_key == dedup))
    bullet_text = f"- {vehicle_label}: {summary}"
    bullet_html = f"<li><strong>{html.escape(vehicle_label)}:</strong> {html.escape(summary)}</li>"
    if existing is not None:
        if existing.status == "pending" and bullet_text not in existing.body_text:
            existing.body_text = f"{existing.body_text}\n{bullet_text}"
            if "</ul>" in existing.body_html:
                existing.body_html = existing.body_html.replace("</ul>", f"{bullet_html}</ul>", 1)
            else:
                existing.body_html = f"{existing.body_html}<ul>{bullet_html}</ul>"
            existing.updated_at = current
            session.flush()
        return existing, False
    digest_title = f"Podsumowanie dzienne alertów ({period_key.removeprefix('digest:')})"
    subject, text_body, html_body = render_alert_email(
        title=digest_title,
        summary=bullet_text,
        severity=severity,
        vehicle_label=vehicle_label,
        app_url=app_url,
        due_label=due_label,
        generated_at=current,
    )
    html_body = html_body.replace(
        f"<p style='margin:0 0 16px;'>{html.escape(bullet_text)}</p>",
        f"<ul style='margin:0 0 16px;padding-left:20px;'>{bullet_html}</ul>",
        1,
    )
    item = AlertEmailOutbox(
        source_account=source_account,
        subscription_id=subscription_id,
        alert_id=None,
        recipient_email=recipient_email,
        alert_type=alert_type,
        severity=severity,
        period_key=period_key,
        dedup_key=dedup,
        subject=subject,
        body_text=text_body,
        body_html=html_body,
        status="pending",
        attempts=0,
        max_attempts=3,
        next_attempt_at=next_attempt_at or current,
        sent_at=None,
        diagnostic_code=None,
        created_at=current,
        updated_at=current,
    )
    session.add(item)
    session.flush()
    return item, True


def enqueue_alert_email(
    session: Session,
    *,
    source_account: str,
    recipient_email: str,
    alert_type: str,
    severity: str,
    period_key: str,
    title: str,
    summary: str,
    vehicle_label: str,
    app_url: str,
    alert_id: UUID | None = None,
    subscription_id: UUID | None = None,
    due_label: str | None = None,
    now: datetime | None = None,
    next_attempt_at: datetime | None = None,
) -> tuple[AlertEmailOutbox, bool]:
    current = now or now_utc()
    dedup = make_dedup_key(source_account, alert_id, recipient_email, alert_type, period_key)
    existing = session.scalar(select(AlertEmailOutbox).where(AlertEmailOutbox.dedup_key == dedup))
    if existing is not None:
        return existing, False
    subject, text_body, html_body = render_alert_email(
        title=title,
        summary=summary,
        severity=severity,
        vehicle_label=vehicle_label,
        app_url=app_url,
        due_label=due_label,
        generated_at=current,
    )
    item = AlertEmailOutbox(
        source_account=source_account,
        subscription_id=subscription_id,
        alert_id=alert_id,
        recipient_email=recipient_email,
        alert_type=alert_type,
        severity=severity,
        period_key=period_key,
        dedup_key=dedup,
        subject=subject,
        body_text=text_body,
        body_html=html_body,
        status="pending",
        attempts=0,
        max_attempts=3,
        next_attempt_at=next_attempt_at or current,
        sent_at=None,
        diagnostic_code=None,
        created_at=current,
        updated_at=current,
    )
    session.add(item)
    session.flush()
    return item, True


def invalidate_pending_for_alert(
    session: Session,
    alert_id: UUID,
    workflow_state: AlertWorkflowState,
    *,
    now: datetime | None = None,
) -> int:
    # Moving an alert to 'todo' keeps open reminders active; done/closed/stale cancels them.
    if workflow_state not in ("done", "closed", "stale"):
        return 0
    current = now or now_utc()
    pending = session.scalars(
        select(AlertEmailOutbox).where(
            AlertEmailOutbox.alert_id == alert_id,
            AlertEmailOutbox.status == "pending",
        )
    ).all()
    for item in pending:
        item.status = "cancelled"
        item.diagnostic_code = f"CANCELLED_{workflow_state.upper()}"
        item.updated_at = current
    session.flush()
    return len(pending)


def dispatch_pending_emails(
    session: Session,
    smtp_settings: SmtpSettings,
    *,
    limit: int = 20,
    now: datetime | None = None,
    sender_fn=send_alert_email,
) -> dict[str, int]:
    current = now or now_utc()
    counts = {"sent": 0, "retried": 0, "failed": 0, "uncertain": 0}
    for _ in range(limit):
        # Atomically lock and claim one pending item at a time so concurrent dispatchers
        # cannot send duplicates and each sent outcome is durably persisted immediately.
        item = session.scalar(
            select(AlertEmailOutbox)
            .where(
                AlertEmailOutbox.status == "pending",
                AlertEmailOutbox.next_attempt_at <= current,
            )
            .order_by(AlertEmailOutbox.next_attempt_at.asc(), AlertEmailOutbox.id.asc())
            .with_for_update(skip_locked=True)
            .limit(1)
        )
        if item is None:
            break
        # Persist durable in-flight claim BEFORE calling SMTP so a crash between
        # SMTP delivery and final commit never causes a silent duplicate send.
        item.attempts += 1
        item.status = "uncertain"
        item.diagnostic_code = "SMTP_DISPATCH_IN_PROGRESS"
        item.updated_at = current
        session.commit()
        outcome_key = "uncertain"
        try:
            sender_fn(
                smtp_settings,
                item.recipient_email,
                item.subject,
                item.body_text,
                item.body_html,
            )
            item.status = "sent"
            item.sent_at = current
            item.diagnostic_code = None
            outcome_key = "sent"
            counts["sent"] += 1
        except (TimeoutError, SmtpAmbiguousError):
            # Ambiguous SMTP outcome: record diagnostic code rather than retrying blindly.
            item.status = "uncertain"
            item.diagnostic_code = "SMTP_AMBIGUOUS_TIMEOUT"
            outcome_key = "uncertain"
            counts["uncertain"] += 1
        except SmtpError:
            if item.attempts >= item.max_attempts:
                item.status = "failed"
                item.diagnostic_code = "SMTP_MAX_ATTEMPTS"
                outcome_key = "failed"
                counts["failed"] += 1
            else:
                item.status = "pending"
                item.next_attempt_at = current + timedelta(minutes=5 * item.attempts)
                item.diagnostic_code = "SMTP_RETRY_SCHEDULED"
                outcome_key = "retried"
                counts["retried"] += 1
        try:
            session.commit()
        except SQLAlchemyError:
            session.rollback()
            logger.warning("alert_email_post_send_commit_failed outbox_id=%s", item.id)
            if outcome_key != "uncertain":
                counts[outcome_key] = max(0, counts[outcome_key] - 1)
                counts["uncertain"] += 1
    return counts


def dispatch_once_for_worker(
    engine,
    smtp_settings: SmtpSettings,
    *,
    limit: int = 20,
    now: datetime | None = None,
    sender_fn=send_alert_email,
) -> dict[str, int]:
    """Run one bounded outbox dispatch pass using a dedicated worker DB session."""
    with Session(engine) as session:
        return dispatch_pending_emails(
            session,
            smtp_settings,
            limit=limit,
            now=now,
            sender_fn=sender_fn,
        )


router = APIRouter(prefix="/api/v1/analytics/email-alerts", tags=["analytics"])
SessionDep = Annotated[Session, Depends(get_session)]


class SubscriptionCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    recipient_email: str = Field(max_length=254)
    alert_types: list[str] = Field(min_length=1, max_length=10)
    severities: list[str] = Field(min_length=1, max_length=5)
    frequency: EmailFrequency = "daily_digest"

    @field_validator("recipient_email")
    @classmethod
    def check_email(cls, value: str) -> str:
        try:
            return validate_email(
                value.strip(), check_deliverability=False, allow_smtputf8=False
            ).normalized
        except EmailNotValidError:
            raise ValueError("Invalid recipient email") from None

    @field_validator("alert_types")
    @classmethod
    def check_types(cls, values: list[str]) -> list[str]:
        unique = sorted(set(values))
        if not unique or any(v not in ALLOWED_ALERT_TYPES for v in unique):
            raise ValueError("Unsupported alert type")
        return unique

    @field_validator("severities")
    @classmethod
    def check_severities(cls, values: list[str]) -> list[str]:
        unique = sorted(set(values))
        if not unique or any(v not in ALLOWED_SEVERITIES for v in unique):
            raise ValueError("Unsupported severity")
        return unique


class SubscriptionPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    alert_types: list[str] | None = None
    severities: list[str] | None = None
    frequency: EmailFrequency | None = None
    active: bool | None = None
    version: int = Field(strict=True, ge=1, le=2147483646)

    @field_validator("alert_types")
    @classmethod
    def check_types(cls, values: list[str] | None) -> list[str] | None:
        if values is None:
            return None
        unique = sorted(set(values))
        if not unique or any(v not in ALLOWED_ALERT_TYPES for v in unique):
            raise ValueError("Unsupported alert type")
        return unique

    @field_validator("severities")
    @classmethod
    def check_severities(cls, values: list[str] | None) -> list[str] | None:
        if values is None:
            return None
        unique = sorted(set(values))
        if not unique or any(v not in ALLOWED_SEVERITIES for v in unique):
            raise ValueError("Unsupported severity")
        return unique


def _serialize_sub(sub: AlertEmailSubscription) -> dict:
    return {
        "id": str(sub.id),
        "recipient_email": sub.recipient_email,
        "alert_types": sub.alert_types.split(",") if sub.alert_types else [],
        "severities": sub.severities.split(",") if sub.severities else [],
        "frequency": sub.frequency,
        "active": sub.active,
        "version": sub.version,
        "updated_at": timestamp(sub.updated_at),
    }


def _serialize_outbox(item: AlertEmailOutbox) -> dict:
    return {
        "id": str(item.id),
        "alert_id": str(item.alert_id) if item.alert_id else None,
        "recipient_email": item.recipient_email,
        "alert_type": item.alert_type,
        "severity": item.severity,
        "period_key": item.period_key,
        "status": item.status,
        "attempts": item.attempts,
        "diagnostic_code": item.diagnostic_code,
        "sent_at": timestamp(item.sent_at),
        "updated_at": timestamp(item.updated_at),
    }


@router.get("/subscriptions", dependencies=[Depends(current_user)])
def list_subscriptions(request: Request, session: SessionDep):
    source = account_key(request.app.state.settings.webfleet_account)
    rows = session.scalars(
        select(AlertEmailSubscription)
        .where(AlertEmailSubscription.source_account == source)
        .order_by(AlertEmailSubscription.normalized_email.asc())
    ).all()
    return {"items": [_serialize_sub(r) for r in rows]}


@router.post("/subscriptions", status_code=201)
def create_subscription(
    payload: SubscriptionCreate,
    request: Request,
    session: SessionDep,
    user: Annotated[User, Depends(editor)],
):
    source = account_key(request.app.state.settings.webfleet_account)
    now = now_utc()
    sub = AlertEmailSubscription(
        source_account=source,
        recipient_email=payload.recipient_email,
        normalized_email=payload.recipient_email.lower(),
        alert_types=",".join(payload.alert_types),
        severities=",".join(payload.severities),
        frequency=payload.frequency,
        active=True,
        version=1,
        created_at=now,
        updated_at=now,
        updated_by=user.id,
    )
    session.add(sub)
    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        raise ApiError(409, "DUPLICATE_RECIPIENT", "Odbiorca jest już zapisany") from None
    session.refresh(sub)
    return _serialize_sub(sub)


@router.patch("/subscriptions/{subscription_id}")
def update_subscription(
    subscription_id: UUID,
    payload: SubscriptionPatch,
    request: Request,
    session: SessionDep,
    user: Annotated[User, Depends(editor)],
):
    source = account_key(request.app.state.settings.webfleet_account)
    sub = session.scalar(
        select(AlertEmailSubscription)
        .where(
            AlertEmailSubscription.id == subscription_id,
            AlertEmailSubscription.source_account == source,
        )
        .with_for_update()
    )
    if sub is None:
        raise ApiError(404, "NOT_FOUND", "Subskrypcja nie istnieje")
    if sub.version != payload.version:
        raise ApiError(409, "VERSION_CONFLICT", "Subskrypcja została już zmieniona")
    if payload.alert_types is not None:
        sub.alert_types = ",".join(payload.alert_types)
    if payload.severities is not None:
        sub.severities = ",".join(payload.severities)
    if payload.frequency is not None:
        sub.frequency = payload.frequency
    now = now_utc()
    if payload.active is not None:
        sub.active = payload.active
        if not payload.active:
            pending_items = session.scalars(
                select(AlertEmailOutbox).where(
                    AlertEmailOutbox.subscription_id == sub.id,
                    AlertEmailOutbox.status == "pending",
                )
            ).all()
            for item in pending_items:
                item.status = "cancelled"
                item.diagnostic_code = "CANCELLED_SUBSCRIPTION_DISABLED"
                item.updated_at = now
    sub.version += 1
    sub.updated_at = now
    sub.updated_by = user.id
    session.commit()
    session.refresh(sub)
    return _serialize_sub(sub)


@router.get("/outbox", dependencies=[Depends(current_user)])
def list_outbox(request: Request, session: SessionDep):
    source = account_key(request.app.state.settings.webfleet_account)
    rows = session.scalars(
        select(AlertEmailOutbox)
        .where(AlertEmailOutbox.source_account == source)
        .order_by(AlertEmailOutbox.created_at.desc())
        .limit(100)
    ).all()
    return {"items": [_serialize_outbox(r) for r in rows]}
