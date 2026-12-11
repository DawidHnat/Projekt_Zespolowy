"""SCRUM-69: deadline cases for the inspection and OC dates of the vehicle card.

The dates have one source: the vehicle card (SCRUM-57/58). A case is one cycle
(vehicle, kind, due date) with a shared handling state; reading is private per user.
Thresholds are the PO decision of 09.12.2026: urgent 7 days for the inspection,
14 days for OC, and a warning window of 30 days.
"""

from datetime import UTC, date, datetime, timedelta
from typing import Literal
from uuid import UUID
from zoneinfo import ZoneInfo

from fastapi import Request
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import and_, case, func, or_, select
from sqlalchemy.orm import Session

from app.core.errors import ApiError
from app.core.models import Vehicle
from app.modules.analytics.models import DeadlineCase, DeadlineCaseReceipt
from app.modules.analytics.service import insert_for
from app.modules.audit.service import record_audit_event
from app.modules.auth.models import User
from app.modules.auth.service import aware

WARSAW = ZoneInfo("Europe/Warsaw")
KINDS = ("inspection", "insurance")
KIND_FIELD = {"inspection": "inspection_due_on", "insurance": "insurance_due_on"}
KIND_LABEL = {"inspection": "Badanie techniczne", "insurance": "Polisa OC"}
URGENT_DAYS = {"inspection": 7, "insurance": 14}
SOON_DAYS = 30
ACTIVE_STATES = ("open", "todo")
URGENCIES = ("overdue", "today", "urgent", "soon", "later")

DeadlineState = Literal["open", "todo", "done", "closed"]


class DeadlineStateBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    state: DeadlineState
    version: int = Field(ge=1)
    reason: str | None = Field(default=None, max_length=500)

    @field_validator("reason")
    @classmethod
    def strip_reason(cls, value: str | None) -> str | None:
        value = value.strip() if value else None
        return value or None


class DeadlineReceiptBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    read: bool


def warsaw_today(now: datetime) -> date:
    return now.astimezone(WARSAW).date()


def urgency_of(kind: str, due_on: date, today: date) -> str:
    days = (due_on - today).days
    if days < 0:
        return "overdue"
    if days == 0:
        return "today"
    if days <= URGENT_DAYS[kind]:
        return "urgent"
    if days <= SOON_DAYS:
        return "soon"
    return "later"


def severity_of(urgency: str) -> str:
    return "urgent" if urgency in ("overdue", "today", "urgent") else "warning"


def urgency_expression(today: date):
    """SQL twin of urgency_of, so filters and counters cover the whole result."""
    return case(
        (DeadlineCase.due_on < today, "overdue"),
        (DeadlineCase.due_on == today, "today"),
        (
            or_(
                and_(
                    DeadlineCase.kind == "inspection",
                    DeadlineCase.due_on <= today + timedelta(days=URGENT_DAYS["inspection"]),
                ),
                and_(
                    DeadlineCase.kind == "insurance",
                    DeadlineCase.due_on <= today + timedelta(days=URGENT_DAYS["insurance"]),
                ),
            ),
            "urgent",
        ),
        (DeadlineCase.due_on <= today + timedelta(days=SOON_DAYS), "soon"),
        else_="later",
    )


def _vehicle_label(vehicle: Vehicle) -> str:
    return f"{vehicle.name} ({vehicle.license_plate})" if vehicle.license_plate else vehicle.name


def _audit(session, item: DeadlineCase, operation, changes, actor_id, request):
    record_audit_event(
        session,
        entity_type="deadline_case",
        entity_id=item.id,
        vehicle_id=item.vehicle_id,
        operation=operation,
        changes=changes,
        actor_id=actor_id,
        actor_type="user" if actor_id else "system",
        source_account=item.source_account,
        request=request,
    )


def _notify(session, item: DeadlineCase, vehicle: Vehicle, today: date, now: datetime) -> None:
    from app.modules.analytics.email_alerts import enqueue_for_active_subscriptions

    urgency = urgency_of(item.kind, item.due_on, today)
    due = item.due_on.strftime("%d.%m.%Y")
    enqueue_for_active_subscriptions(
        session,
        source_account=item.source_account,
        alert_id=item.id,
        alert_type="document_expiry",
        severity=severity_of(urgency),
        # One message per cycle, severity and reopening; escalation is a new message.
        period_key=f"{item.kind}:{item.due_on.isoformat()}:{severity_of(urgency)}:v{item.version}",
        title=f"{KIND_LABEL[item.kind]}: termin {due}",
        summary=f"Pojazd {_vehicle_label(vehicle)} — {KIND_LABEL[item.kind].lower()} do {due}.",
        vehicle_label=_vehicle_label(vehicle),
        app_url="/#alerts",
        due_label=due,
        now=now,
    )
    item.notified_severity = severity_of(urgency)


def _resolve_by_date(session, item, new_due, now, actor_id, request) -> None:
    from app.modules.analytics.email_alerts import invalidate_pending_for_alert

    before = {"state": item.state, "version": item.version}
    item.state = "done"
    item.resolution = "date_changed"
    item.new_due_on = new_due
    item.reason = None
    item.updated_at = now
    item.updated_by = actor_id
    item.version += 1
    _audit(
        session,
        item,
        "deadline_case.resolved_by_date",
        {
            "state": {"before": before["state"], "after": "done"},
            "resolution": {"before": None, "after": "date_changed"},
            "due_on": {"before": item.due_on.isoformat(), "after": item.due_on.isoformat()},
            "new_due_on": {"before": None, "after": new_due.isoformat()},
            "version": {"before": before["version"], "after": item.version},
        },
        actor_id,
        request,
    )
    invalidate_pending_for_alert(session, item.id, "done")


def move_vehicle_cases(session: Session, source_id: UUID, target_id: UUID) -> None:
    """Move the cases of a vehicle merged into another (SCRUM-60 link-source).

    The caller holds both Vehicle locks. A cycle both vehicles have keeps the target
    case; read receipts are merged (earliest read wins) and the duplicate is removed
    together with its pending reminders.
    """
    from app.modules.analytics.email_alerts import invalidate_pending_for_alert

    targets = {
        (item.kind, item.due_on): item
        for item in session.scalars(
            select(DeadlineCase)
            .where(DeadlineCase.vehicle_id == target_id)
            .order_by(DeadlineCase.id)
            .with_for_update()
        ).all()
    }
    for item in session.scalars(
        select(DeadlineCase)
        .where(DeadlineCase.vehicle_id == source_id)
        .order_by(DeadlineCase.id)
        .with_for_update()
    ).all():
        target = targets.get((item.kind, item.due_on))
        if target is None:
            item.vehicle_id = target_id
            targets[(item.kind, item.due_on)] = item
            continue
        receipts = {
            receipt.user_id: receipt
            for receipt in session.scalars(
                select(DeadlineCaseReceipt).where(DeadlineCaseReceipt.case_id == target.id)
            ).all()
        }
        for receipt in session.scalars(
            select(DeadlineCaseReceipt).where(DeadlineCaseReceipt.case_id == item.id)
        ).all():
            kept = receipts.get(receipt.user_id)
            if kept is None:
                session.add(
                    DeadlineCaseReceipt(
                        case_id=target.id, user_id=receipt.user_id, read_at=receipt.read_at
                    )
                )
            elif receipt.read_at < kept.read_at:
                kept.read_at = receipt.read_at
            session.delete(receipt)
        invalidate_pending_for_alert(session, item.id, "closed")
        session.flush()
        session.delete(item)
    session.flush()


def sync_vehicle_cases(
    session: Session,
    source: str,
    vehicle: Vehicle,
    *,
    now: datetime,
    actor_id: UUID | None = None,
    request: Request | None = None,
) -> None:
    """Bring the cases of one vehicle in line with its card dates (idempotent)."""
    today = warsaw_today(now)
    for kind, field in KIND_FIELD.items():
        current = getattr(vehicle, field)
        active = session.scalars(
            select(DeadlineCase)
            .where(
                DeadlineCase.vehicle_id == vehicle.id,
                DeadlineCase.kind == kind,
                DeadlineCase.state.in_(ACTIVE_STATES),
            )
            .with_for_update()
            .execution_options(populate_existing=True)
        ).all()
        for item in active:
            # A cleared date keeps the case: a missing date is not a handled deadline.
            if current is not None and current != item.due_on:
                _resolve_by_date(session, item, current, now, actor_id, request)
            elif (
                not vehicle.archived
                # A cleared card date keeps the case open but sends no new reminders:
                # there is no current deadline to escalate (PO to confirm).
                and current is not None
                and severity_of(urgency_of(kind, item.due_on, today)) == "urgent"
                and item.notified_severity != "urgent"
            ):
                # Time passed the urgent threshold since the warning: notify once more.
                _notify(session, item, vehicle, today, now)
        if current is None or vehicle.archived or (current - today).days > SOON_DAYS:
            continue
        # Locked like the active cases: a parallel read and the worker must not both
        # reopen the same cycle (canonical order Vehicle -> DeadlineCase).
        existing = session.scalar(
            select(DeadlineCase)
            .where(
                DeadlineCase.vehicle_id == vehicle.id,
                DeadlineCase.kind == kind,
                DeadlineCase.due_on == current,
            )
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        if existing is not None:
            # A date moved away and back again reopens its own cycle; a case the team
            # closed or handled on purpose stays as decided.
            if existing.state == "done" and existing.resolution == "date_changed":
                before = existing.version
                existing.state = "open"
                existing.resolution = None
                existing.new_due_on = None
                existing.updated_at = now
                existing.updated_by = actor_id
                existing.version += 1
                _audit(
                    session,
                    existing,
                    "deadline_case.reopened_by_date",
                    {
                        "state": {"before": "done", "after": "open"},
                        "version": {"before": before, "after": existing.version},
                    },
                    actor_id,
                    request,
                )
                _notify(session, existing, vehicle, today, now)
            continue
        inserted = session.scalar(
            insert_for(session, DeadlineCase)
            .values(
                source_account=source,
                vehicle_id=vehicle.id,
                kind=kind,
                due_on=current,
                state="open",
                created_at=now,
                updated_at=now,
                updated_by=None,
                version=1,
            )
            .on_conflict_do_nothing(index_elements=["vehicle_id", "kind", "due_on"])
            .returning(DeadlineCase.id)
        )
        if inserted is not None:
            item = session.get(DeadlineCase, inserted)
            _audit(
                session,
                item,
                "deadline_case.created",
                {
                    "kind": {"before": None, "after": kind},
                    "due_on": {"before": None, "after": current.isoformat()},
                    "state": {"before": None, "after": "open"},
                },
                None,
                request,
            )
            _notify(session, item, vehicle, today, now)


def sync_source_cases(session: Session, source: str, *, now: datetime) -> None:
    today = warsaw_today(now)
    horizon = today + timedelta(days=SOON_DAYS)
    with_active = select(DeadlineCase.vehicle_id).where(
        DeadlineCase.source_account == source, DeadlineCase.state.in_(ACTIVE_STATES)
    )
    candidates = session.scalars(
        select(Vehicle.id)
        .where(
            Vehicle.source_account == source,
            or_(
                Vehicle.inspection_due_on <= horizon,
                Vehicle.insurance_due_on <= horizon,
                Vehicle.id.in_(with_active),
            ),
        )
        .order_by(Vehicle.id)
    ).all()
    for vehicle_id in candidates:
        # Decide on the current card under its lock (Vehicle -> DeadlineCase): a date
        # changed after the candidate query must not reopen the previous cycle.
        vehicle = session.scalar(
            select(Vehicle)
            .where(Vehicle.id == vehicle_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        if vehicle is not None:
            sync_vehicle_cases(session, source, vehicle, now=now)


def _payload(item, vehicle, user_name, read_at, today):
    current_due = getattr(vehicle, KIND_FIELD[item.kind])
    urgency = urgency_of(item.kind, item.due_on, today)
    return {
        "id": str(item.id),
        "kind": item.kind,
        "due_on": item.due_on.isoformat(),
        "current_due_on": current_due.isoformat() if current_due else None,
        "days_left": (item.due_on - today).days,
        "urgency": urgency,
        "severity": severity_of(urgency),
        "state": item.state,
        "reason": item.reason,
        "resolution": item.resolution,
        "new_due_on": item.new_due_on.isoformat() if item.new_due_on else None,
        "updated_at": aware(item.updated_at).isoformat(),
        "updated_by": user_name,
        "version": item.version,
        "read_at": aware(read_at).isoformat() if read_at else None,
        "vehicle": {
            "id": str(vehicle.id),
            "name": vehicle.name,
            "license_plate": vehicle.license_plate,
            "archived": vehicle.archived,
            "card_version": vehicle.card_version,
        },
    }


def list_cases(
    session: Session,
    source: str,
    user: User,
    *,
    now: datetime,
    q: str = "",
    state: str = "active",
    kind: str | None = None,
    vehicle_id: UUID | None = None,
    urgency: str | None = None,
    read: bool | None = None,
    sort: str = "due_asc",
    page: int = 1,
    page_size: int = 25,
) -> dict:
    today = warsaw_today(now)
    level = urgency_expression(today)
    base = [DeadlineCase.source_account == source, Vehicle.source_account == source]
    if kind:
        base.append(DeadlineCase.kind == kind)
    if vehicle_id:
        base.append(DeadlineCase.vehicle_id == vehicle_id)
    needle = q.strip()
    if needle:
        pattern = f"%{needle.lower()}%"
        base.append(
            or_(
                func.lower(Vehicle.name).like(pattern),
                func.lower(func.coalesce(Vehicle.license_plate, "")).like(pattern),
            )
        )
    joined = (
        select(DeadlineCase, Vehicle, User.display_name, DeadlineCaseReceipt.read_at)
        .join(Vehicle, Vehicle.id == DeadlineCase.vehicle_id)
        .outerjoin(User, User.id == DeadlineCase.updated_by)
        .outerjoin(
            DeadlineCaseReceipt,
            and_(
                DeadlineCaseReceipt.case_id == DeadlineCase.id,
                DeadlineCaseReceipt.user_id == user.id,
            ),
        )
        .where(*base)
    )
    query = joined
    if state == "active":
        query = query.where(DeadlineCase.state.in_(ACTIVE_STATES))
    elif state != "all":
        query = query.where(DeadlineCase.state == state)
    if urgency:
        query = query.where(level == urgency)
    if read is not None:
        query = query.where(
            DeadlineCaseReceipt.read_at.is_not(None)
            if read
            else DeadlineCaseReceipt.read_at.is_(None)
        )
    total = session.scalar(select(func.count()).select_from(query.subquery()))
    order = {
        "due_asc": (DeadlineCase.due_on.asc(), Vehicle.name, DeadlineCase.id),
        "due_desc": (DeadlineCase.due_on.desc(), Vehicle.name, DeadlineCase.id),
        "vehicle": (Vehicle.name, DeadlineCase.due_on.asc(), DeadlineCase.id),
    }[sort]
    rows = session.execute(query.order_by(*order).offset((page - 1) * page_size).limit(page_size))
    items = [_payload(item, vehicle, name, read_at, today) for item, vehicle, name, read_at in rows]

    # Counters cover the open cases of the same filters (vehicle, kind, search, urgency,
    # read), across all pages. They always count open work: with a "done"/"closed"/"all"
    # state filter they show the open cases of that range, with "open"/"todo" only those.
    level_col = level.label("level")
    counted_states = (state,) if state in ACTIVE_STATES else ACTIVE_STATES
    counted = joined.add_columns(level_col).where(DeadlineCase.state.in_(counted_states))
    if urgency:
        counted = counted.where(level == urgency)
    if read is not None:
        counted = counted.where(
            DeadlineCaseReceipt.read_at.is_not(None)
            if read
            else DeadlineCaseReceipt.read_at.is_(None)
        )
    active_rows = counted.subquery()
    c = active_rows.c
    summary_row = session.execute(
        select(
            func.count(),
            func.count().filter(c.state == "todo"),
            func.count().filter(c.level == "overdue"),
            func.count().filter(c.level.in_(("today", "urgent"))),
            func.count().filter(c.kind == "inspection"),
            func.count().filter(c.kind == "insurance"),
            func.count().filter(c.level == "today"),
            func.count().filter(c.level == "urgent"),
            func.count().filter(c.level == "soon"),
        ).select_from(active_rows)
    ).one()
    most = session.execute(
        joined.where(DeadlineCase.state.in_(ACTIVE_STATES))
        .order_by(DeadlineCase.due_on.asc(), Vehicle.name, DeadlineCase.id)
        .limit(1)
    ).first()
    missing_scope = [Vehicle.source_account == source, Vehicle.archived.is_(False)]
    if vehicle_id:
        missing_scope.append(Vehicle.id == vehicle_id)
    missing = session.execute(
        select(
            func.count().filter(Vehicle.inspection_due_on.is_(None)),
            func.count().filter(Vehicle.insurance_due_on.is_(None)),
        ).where(*missing_scope)
    ).one()
    return {
        "items": items,
        "total": total,
        "page": page,
        "page_size": page_size,
        "today": today.isoformat(),
        "thresholds": {
            "inspection_urgent_days": URGENT_DAYS["inspection"],
            "insurance_urgent_days": URGENT_DAYS["insurance"],
            "soon_days": SOON_DAYS,
        },
        "summary": {
            "open": summary_row[0],
            "todo": summary_row[1],
            "overdue": summary_row[2],
            "urgent": summary_row[3],
            "by_kind": {"inspection": summary_row[4], "insurance": summary_row[5]},
            "by_urgency": {
                "overdue": summary_row[2],
                "today": summary_row[6],
                "urgent": summary_row[7],
                "soon": summary_row[8],
            },
            "most_urgent": _payload(*most, today) if most else None,
        },
        "missing_dates": {"inspection": missing[0], "insurance": missing[1]},
    }


def find_case(session: Session, source: str, case_id: UUID, *, lock: bool = False):
    statement = select(DeadlineCase).where(
        DeadlineCase.id == case_id, DeadlineCase.source_account == source
    )
    if lock:
        # The unlocked probe may already be in the identity map: refresh it under the lock.
        statement = statement.with_for_update().execution_options(populate_existing=True)
    item = session.scalar(statement)
    if not item:
        raise ApiError(404, "NOT_FOUND", "Sprawa terminu nie istnieje")
    return item


def change_state(
    session: Session,
    source: str,
    case_id: UUID,
    body: DeadlineStateBody,
    user: User,
    *,
    now: datetime,
    request: Request | None = None,
) -> dict:
    from app.modules.analytics.email_alerts import invalidate_pending_for_alert

    # Canonical lock order: Vehicle -> DeadlineCase.
    probe = find_case(session, source, case_id)
    vehicle = session.scalar(
        select(Vehicle)
        .where(Vehicle.id == probe.vehicle_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    item = find_case(session, source, case_id, lock=True)
    if item.version != body.version:
        raise ApiError(
            409, "VERSION_CONFLICT", "Sprawa zmieniła się w międzyczasie. Odśwież listę."
        )
    if body.state == item.state:
        raise ApiError(409, "STATE_UNCHANGED", "Sprawa ma już ten stan")
    if item.resolution == "date_changed":
        # Resolved by a new card date: its history stays as recorded.
        raise ApiError(
            409,
            "CASE_OUTDATED",
            "Termin pojazdu już się zmienił. Ta sprawa dotyczy poprzedniej daty.",
        )
    if body.state in ("done", "closed") and not body.reason:
        raise ApiError(
            422,
            "REASON_REQUIRED",
            "Podaj powód: obsłużenie lub zamknięcie bez zmiany terminu wymaga uzasadnienia",
        )
    if body.state in ACTIVE_STATES and item.state in ("done", "closed"):
        current = getattr(vehicle, KIND_FIELD[item.kind])
        if current != item.due_on:
            raise ApiError(
                409,
                "CASE_OUTDATED",
                "Termin pojazdu już się zmienił. Ta sprawa dotyczy poprzedniej daty.",
            )
    before = {"state": item.state, "reason": item.reason, "version": item.version}
    item.state = body.state
    item.reason = body.reason if body.state in ("done", "closed") else None
    item.resolution = "handled" if body.state == "done" else None
    item.new_due_on = None
    item.updated_at = now
    item.updated_by = user.id
    item.version += 1
    _audit(
        session,
        item,
        "deadline_case.state_changed",
        {
            "state": {"before": before["state"], "after": item.state},
            "reason": {"before": before["reason"], "after": item.reason},
            "version": {"before": before["version"], "after": item.version},
        },
        user.id,
        request,
    )
    if item.state in ("done", "closed"):
        invalidate_pending_for_alert(session, item.id, item.state)
    session.flush()
    read_at = session.scalar(
        select(DeadlineCaseReceipt.read_at).where(
            DeadlineCaseReceipt.case_id == item.id, DeadlineCaseReceipt.user_id == user.id
        )
    )
    return _payload(item, vehicle, user.display_name, read_at, warsaw_today(now))


def set_receipt(session: Session, source: str, case_id: UUID, read: bool, user: User, now):
    find_case(session, source, case_id)
    if read:
        session.execute(
            insert_for(session, DeadlineCaseReceipt)
            .values(case_id=case_id, user_id=user.id, read_at=now)
            .on_conflict_do_nothing(index_elements=["case_id", "user_id"])
        )
        read_at = session.get(DeadlineCaseReceipt, (case_id, user.id)).read_at
        return {"read_at": aware(read_at).isoformat()}
    session.execute(
        DeadlineCaseReceipt.__table__.delete().where(
            DeadlineCaseReceipt.case_id == case_id, DeadlineCaseReceipt.user_id == user.id
        )
    )
    return {"read_at": None}


def evaluate_deadlines_once(engine, source: str, *, now: datetime | None = None) -> None:
    """Background pass of the worker: cases follow the clock even when nobody opens Alerty."""
    with Session(engine) as session:
        sync_source_cases(session, source, now=now or datetime.now(UTC))
        session.commit()
