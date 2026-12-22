from datetime import date
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import Response
from sqlalchemy import and_, delete, func, select
from sqlalchemy.orm import Session

from app.core.database import get_session
from app.core.errors import ApiError
from app.core.models import Vehicle
from app.modules.analytics.deadlines import (
    DeadlineReceiptBody,
    DeadlineStateBody,
    change_state,
    list_cases,
    set_receipt,
    sync_source_cases,
)
from app.modules.analytics.models import Alert, AlertReceipt, Rule
from app.modules.analytics.reports import (
    ReportSort,
    SortOrder,
    build_fleet_report,
    export_fleet_report_csv,
)
from app.modules.analytics.schemas import ReceiptBody, RuleCreate, RuleUpdate
from app.modules.analytics.service import (
    evaluate_distance_rules,
    insert_for,
    require_vehicle,
    rule_payload,
)
from app.modules.analytics.usage import period_usage
from app.modules.auth.models import User
from app.modules.auth.service import aware, check_origin, current_user, editor, now_utc
from app.modules.fleet.sync import account_key

router = APIRouter(prefix="/api/v1/analytics", tags=["analytics"])
SessionDep = Annotated[Session, Depends(get_session)]
UserDep = Annotated[User, Depends(current_user)]
EditorDep = Annotated[User, Depends(editor)]
Page = Annotated[int, Query(ge=1, le=100_000)]
PageSize = Annotated[int, Query(ge=1, le=100)]


def source_key(request: Request):
    return account_key(request.app.state.settings.webfleet_account)


def find_rule(session, source, rule_id, *, lock=False):
    statement = select(Rule).where(Rule.id == rule_id, Rule.source_account == source)
    if lock:
        statement = statement.with_for_update()
    rule = session.scalar(statement)
    if not rule:
        raise ApiError(404, "NOT_FOUND", "Reguła nie istnieje")
    return rule


@router.get("/usage")
def vehicle_usage(
    request: Request,
    session: SessionDep,
    _: UserDep,
    from_day: date,
    through: date,
    vehicle_ids: Annotated[list[UUID], Query(min_length=1, max_length=10)],
):
    return period_usage(session, source_key(request), vehicle_ids, from_day, through)


@router.get("/rules")
def rules(
    request: Request, session: SessionDep, _: UserDep, page: Page = 1, page_size: PageSize = 25
):
    query = (
        select(Rule, Vehicle.name, Vehicle.license_plate)
        .outerjoin(
            Vehicle,
            and_(Vehicle.id == Rule.vehicle_id, Vehicle.source_account == Rule.source_account),
        )
        .where(Rule.source_account == source_key(request))
    )
    total = session.scalar(select(func.count()).select_from(query.subquery()))
    rows = session.execute(query.order_by(Rule.id).offset((page - 1) * page_size).limit(page_size))
    return {
        "items": [
            {**rule_payload(rule), "vehicle_name": name, "license_plate": plate}
            for rule, name, plate in rows
        ],
        "total": total,
        "page": page,
        "page_size": page_size,
    }


@router.post("/rules", status_code=201)
def create_rule(body: RuleCreate, request: Request, session: SessionDep, _: EditorDep):
    source = source_key(request)
    require_vehicle(session, source, body.vehicle_id)
    rule = Rule(source_account=source, **body.model_dump())
    session.add(rule)
    session.flush()
    evaluate_distance_rules(
        session, source, rule_id=rule.id, stale_seconds=request.app.state.settings.stale_seconds
    )
    session.commit()
    return rule_payload(rule)


@router.patch("/rules/{rule_id}")
def update_rule(
    rule_id: UUID, body: RuleUpdate, request: Request, session: SessionDep, _: EditorDep
):
    source = source_key(request)
    rule = find_rule(session, source, rule_id, lock=True)
    changes = body.model_dump(exclude_unset=True)
    if "vehicle_id" in changes:
        require_vehicle(session, source, changes["vehicle_id"])
    for key, value in changes.items():
        setattr(rule, key, value)
    session.flush()
    evaluate_distance_rules(
        session, source, rule_id=rule.id, stale_seconds=request.app.state.settings.stale_seconds
    )
    session.commit()
    return rule_payload(rule)


@router.get("/alerts")
def alerts(
    request: Request,
    session: SessionDep,
    user: UserDep,
    read: bool | None = None,
    page: Page = 1,
    page_size: PageSize = 25,
):
    query = (
        select(Alert, AlertReceipt.read_at, Vehicle.name, Vehicle.license_plate)
        .join(Rule, Rule.id == Alert.rule_id)
        .join(
            Vehicle,
            and_(Vehicle.id == Alert.vehicle_id, Vehicle.source_account == Rule.source_account),
        )
        .outerjoin(
            AlertReceipt, and_(AlertReceipt.alert_id == Alert.id, AlertReceipt.user_id == user.id)
        )
        .where(Rule.source_account == source_key(request))
    )
    if read is not None:
        query = query.where(
            AlertReceipt.read_at.is_not(None) if read else AlertReceipt.read_at.is_(None)
        )
    total = session.scalar(select(func.count()).select_from(query.subquery()))
    rows = session.execute(
        query.order_by(Alert.occurred_at.desc(), Alert.id)
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    return {
        "items": [
            {
                "id": str(alert.id),
                "vehicle_id": str(alert.vehicle_id),
                "vehicle_name": vehicle_name,
                "license_plate": license_plate,
                "rule_id": str(alert.rule_id),
                "event_day": alert.event_day.isoformat(),
                "occurred_at": aware(alert.occurred_at).isoformat(),
                "threshold_km": float(alert.threshold_km),
                "distance_km": float(alert.distance_km),
                "coverage": "partial",
                "read_at": aware(read_at).isoformat() if read_at else None,
            }
            for alert, read_at, vehicle_name, license_plate in rows
        ],
        "total": total,
        "page": page,
        "page_size": page_size,
    }


@router.patch("/alerts/{alert_id}/receipt", dependencies=[Depends(check_origin)])
def receipt(
    alert_id: UUID, body: ReceiptBody, request: Request, session: SessionDep, user: UserDep
):
    alert = session.scalar(
        select(Alert.id)
        .join(Rule, Rule.id == Alert.rule_id)
        .where(Alert.id == alert_id, Rule.source_account == source_key(request))
    )
    if not alert:
        raise ApiError(404, "NOT_FOUND", "Alert nie istnieje")
    read_at = None
    if body.read:
        statement = (
            insert_for(session, AlertReceipt)
            .values(alert_id=alert_id, user_id=user.id, read_at=now_utc())
            .on_conflict_do_nothing(index_elements=[AlertReceipt.alert_id, AlertReceipt.user_id])
        )
        session.execute(statement)
        read_at = session.get(AlertReceipt, (alert_id, user.id)).read_at
    else:
        session.execute(
            delete(AlertReceipt).where(
                AlertReceipt.alert_id == alert_id, AlertReceipt.user_id == user.id
            )
        )
    session.commit()
    return {"read_at": aware(read_at).isoformat() if read_at else None}


@router.get("/deadlines")
def deadline_cases(
    request: Request,
    session: SessionDep,
    user: UserDep,
    q: Annotated[str, Query(max_length=100)] = "",
    state: Literal["active", "open", "todo", "done", "closed", "all"] = "active",
    kind: Literal["inspection", "insurance"] | None = None,
    vehicle_id: UUID | None = None,
    urgency: Literal["overdue", "today", "urgent", "soon", "later"] | None = None,
    read: bool | None = None,
    sort: Literal["due_asc", "due_desc", "vehicle"] = "due_asc",
    page: Page = 1,
    page_size: PageSize = 25,
):
    """SCRUM-69: shared deadline queue for inspection and OC dates of the vehicle card."""
    source = source_key(request)
    now = now_utc()
    sync_source_cases(session, source, now=now)
    session.commit()
    return list_cases(
        session,
        source,
        user,
        now=now,
        q=q,
        state=state,
        kind=kind,
        vehicle_id=vehicle_id,
        urgency=urgency,
        read=read,
        sort=sort,
        page=page,
        page_size=page_size,
    )


@router.patch("/deadlines/{case_id}", dependencies=[Depends(check_origin)])
def update_deadline_case(
    case_id: UUID,
    body: DeadlineStateBody,
    request: Request,
    session: SessionDep,
    user: EditorDep,
):
    result = change_state(
        session, source_key(request), case_id, body, user, now=now_utc(), request=request
    )
    session.commit()
    return result


@router.patch("/deadlines/{case_id}/receipt", dependencies=[Depends(check_origin)])
def deadline_receipt(
    case_id: UUID,
    body: DeadlineReceiptBody,
    request: Request,
    session: SessionDep,
    user: UserDep,
):
    result = set_receipt(session, source_key(request), case_id, body.read, user, now_utc())
    session.commit()
    return result


@router.get("/reports/fleet")
def fleet_report(
    request: Request,
    session: SessionDep,
    _: UserDep,
    from_day: date,
    through: date,
    vehicle_id: UUID | None = None,
    driver_id: UUID | None = None,
    sort: ReportSort = "distance_km",
    order: SortOrder = "desc",
    page: Page = 1,
    page_size: PageSize = 25,
):
    """SCRUM-50: Filterable, sortable and paginated fleet report over persisted history."""
    return build_fleet_report(
        session,
        source_key(request),
        from_day,
        through,
        vehicle_id=vehicle_id,
        driver_id=driver_id,
        sort=sort,
        order=order,
        page=page,
        page_size=page_size,
    )


@router.get("/reports/fleet/export.csv")
def fleet_report_export_csv(
    request: Request,
    session: SessionDep,
    _: UserDep,
    from_day: date,
    through: date,
    vehicle_id: UUID | None = None,
    driver_id: UUID | None = None,
    sort: ReportSort = "distance_km",
    order: SortOrder = "desc",
):
    """SCRUM-50: Export full filtered fleet report as UTF-8 BOM CSV with formula protection."""
    payload = export_fleet_report_csv(
        session,
        source_key(request),
        from_day,
        through,
        vehicle_id=vehicle_id,
        driver_id=driver_id,
        sort=sort,
        order=order,
    )
    filename = f"raport-floty-{from_day.isoformat()}_{through.isoformat()}.csv"
    return Response(
        content=payload,
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Cache-Control": "no-store",
        },
    )
