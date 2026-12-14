import hashlib
import json
from datetime import UTC, datetime
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.database import get_session
from app.core.errors import ApiError
from app.core.models import Measurement, Vehicle
from app.modules.auth.models import User
from app.modules.auth.service import aware, current_user, editor
from app.modules.fleet.sync import account_key
from app.modules.maintenance.entries import create_oil_entry
from app.modules.maintenance.models import OilChange, OilMutation, OilPlan
from app.modules.maintenance.schemas import ChangeCreate, IntervalUpdate
from app.modules.maintenance.service import WARSAW, list_page, payload

router = APIRouter(
    prefix="/api/v1/maintenance", tags=["maintenance"], dependencies=[Depends(current_user)]
)
SessionDep = Annotated[Session, Depends(get_session)]
EditorDep = Annotated[User, Depends(editor)]
Status = Literal["unconfigured", "insufficient_data", "in_time", "due", "overdue"]


def vehicle_for(session, request, identity, lock=False):
    query = select(Vehicle).where(
        Vehicle.id == identity,
        Vehicle.source_account == account_key(request.app.state.settings.webfleet_account),
        Vehicle.active.is_(True),
    )
    if lock:
        query = query.with_for_update()
    vehicle = session.scalar(query)
    if not vehicle:
        raise ApiError(404, "NOT_FOUND", "Pojazd nie istnieje")
    return vehicle


@router.get("/oil")
def oil_list(
    request: Request,
    session: SessionDep,
    q: Annotated[str, Query(max_length=100)] = "",
    status: Status | None = None,
    page: Annotated[int, Query(ge=1, le=100000)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 25,
):
    settings = request.app.state.settings
    return list_page(
        session,
        account_key(settings.webfleet_account),
        settings.stale_seconds,
        q.strip(),
        status,
        page,
        page_size,
    )


@router.get("/oil/{vehicle_id}")
def oil_detail(vehicle_id: UUID, request: Request, session: SessionDep):
    vehicle = vehicle_for(session, request, vehicle_id)
    return payload(
        vehicle,
        session.get(Measurement, vehicle_id),
        session.get(OilPlan, vehicle_id),
        datetime.now(UTC),
        request.app.state.settings.stale_seconds,
    )


def change_payload(change, author):
    return {
        "id": str(change.id),
        "performed_day": change.performed_day.isoformat(),
        "odometer_km": float(change.odometer_km),
        "scope": change.scope,
        "author": author,
        "recorded_at": aware(change.recorded_at).isoformat(),
    }


@router.get("/oil/{vehicle_id}/history")
def history(
    vehicle_id: UUID,
    request: Request,
    session: SessionDep,
    page: Annotated[int, Query(ge=1, le=100000)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 25,
):
    vehicle_for(session, request, vehicle_id)
    query = (
        select(OilChange, User.display_name)
        .join(User, User.id == OilChange.author_id)
        .where(OilChange.vehicle_id == vehicle_id)
    )
    total = session.scalar(select(func.count()).select_from(query.subquery()))
    rows = session.execute(
        query.order_by(OilChange.performed_day.desc(), OilChange.id)
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    return {
        "items": [change_payload(*row) for row in rows],
        "total": total,
        "page": page,
        "page_size": page_size,
    }


def begin_mutation(session, request, vehicle_id, body, user, kind):
    vehicle_for(session, request, vehicle_id, lock=True)
    fingerprint = hashlib.sha256(
        json.dumps(
            {"kind": kind, "user": str(user.id), "body": body.model_dump(mode="json")},
            sort_keys=True,
        ).encode()
    ).hexdigest()
    previous = session.get(OilMutation, (vehicle_id, body.request_id))
    if previous:
        if previous.fingerprint != fingerprint:
            raise ApiError(409, "OIL_REQUEST_CONFLICT", "Identyfikator zapisu ma inne dane")
        return None, fingerprint, {"version": previous.result_version}
    plan = session.get(OilPlan, vehicle_id)
    if (plan.version if plan else 0) != body.version:
        raise ApiError(409, "OIL_VERSION_CONFLICT", "Dane serwisu zmieniły się podczas edycji")
    if plan is None:
        plan = OilPlan(vehicle_id=vehicle_id, version=1, interval_km=10000, interval_days=365)
        session.add(plan)
    else:
        plan.version += 1
    return plan, fingerprint, None


def finish(session, vehicle_id, body, fingerprint, plan):
    session.add(
        OilMutation(
            vehicle_id=vehicle_id,
            request_id=body.request_id,
            fingerprint=fingerprint,
            result_version=plan.version,
        )
    )
    session.commit()
    return {"version": plan.version}


@router.put("/oil/{vehicle_id}/interval")
def set_interval(
    vehicle_id: UUID, body: IntervalUpdate, request: Request, session: SessionDep, user: EditorDep
):
    plan, fingerprint, replay = begin_mutation(session, request, vehicle_id, body, user, "interval")
    if replay:
        return replay
    if plan.last_day and plan.last_day.year + (body.interval_days // 365) >= 9999:
        raise ApiError(422, "OIL_INVALID_HISTORY", "Termin wykracza poza kalendarz")
    plan.interval_km, plan.interval_days = body.interval_km, body.interval_days
    return finish(session, vehicle_id, body, fingerprint, plan)


@router.post("/oil/{vehicle_id}/changes")
def add_change(
    vehicle_id: UUID, body: ChangeCreate, request: Request, session: SessionDep, user: EditorDep
):
    if body.performed_day > datetime.now(UTC).astimezone(WARSAW).date():
        raise ApiError(422, "OIL_INVALID_HISTORY", "Data wymiany jest w przyszłości")
    plan, fingerprint, replay = begin_mutation(session, request, vehicle_id, body, user, "change")
    if replay:
        return replay
    duplicate = session.scalar(
        select(OilChange.id).where(
            OilChange.vehicle_id == vehicle_id, OilChange.performed_day == body.performed_day
        )
    )
    if duplicate:
        raise ApiError(409, "OIL_DUPLICATE_DAY", "Wymiana dla tego dnia już istnieje")
    before = session.scalar(
        select(func.max(OilChange.odometer_km)).where(
            OilChange.vehicle_id == vehicle_id, OilChange.performed_day < body.performed_day
        )
    )
    after = session.scalar(
        select(func.min(OilChange.odometer_km)).where(
            OilChange.vehicle_id == vehicle_id, OilChange.performed_day > body.performed_day
        )
    )
    if (before is not None and body.odometer_km < before) or (
        after is not None and body.odometer_km > after
    ):
        raise ApiError(422, "OIL_INVALID_HISTORY", "Przebieg jest niespójny z historią wymian")
    change = OilChange(
        vehicle_id=vehicle_id,
        performed_day=body.performed_day,
        odometer_km=body.odometer_km,
        scope=body.scope,
        author_id=user.id,
        recorded_at=datetime.now(UTC),
    )
    session.add(change)
    session.flush()
    # SCRUM-92: the single maintenance history entry of this oil change.
    create_oil_entry(session, change, user.id, change.recorded_at)
    if plan.last_day is None or body.performed_day > plan.last_day:
        plan.last_day, plan.last_odometer_km = body.performed_day, body.odometer_km
    return finish(session, vehicle_id, body, fingerprint, plan)
