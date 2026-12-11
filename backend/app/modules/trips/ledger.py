"""SCRUM-71: monthly mileage log with manual entries, local corrections and exclusions.

One table of trips serves both sources: WEBFLEET trips (raw rows, never edited here)
and manual entries (``origin='manual'``, never touched by the importer). Corrections,
purpose, driver and exclusion of any entry live in its versioned annotation, so a
re-import neither overwrites them nor brings an excluded entry back.
"""

import re
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session, aliased

from app.core.database import get_session
from app.core.errors import ApiError
from app.core.models import Driver, Vehicle
from app.modules.audit.service import build_diff, record_audit_event
from app.modules.auth.models import User
from app.modules.auth.service import aware, check_origin, current_user, editor, now_utc
from app.modules.drivers.compatibility import evaluate_driver_vehicle
from app.modules.drivers.models import DriverCategory
from app.modules.fleet.sync import account_key
from app.modules.trips.models import Trip, TripAnnotation, TripLedgerOrder
from app.modules.trips.order import (
    apply_order,
    continuity_map,
    effective_columns,
    last_active,
    last_before,
    month_rows,
    ordered_month,
    stored_orders,
)
from app.modules.trips.service import WARSAW, calendar_window

router = APIRouter(prefix="/api/v1/trips", tags=["trips"])
SessionDep = Annotated[Session, Depends(get_session)]
EditorDep = Annotated[User, Depends(editor)]
MONTH = re.compile(r"^(\d{4})-(0[1-9]|1[0-2])$")
MIN_YEAR, MAX_YEAR = 2000, 2999
TIME = re.compile(r"^([01]\d|2[0-3]):([0-5]\d)$")
MAX_DISTANCE = Decimal("99999999.999")


def _clean(value: str | None, *, single_line: bool) -> str | None:
    if value is None:
        return None
    for char in value:
        if (ord(char) < 32 and char not in "\n\r\t") or 0xD800 <= ord(char) <= 0xDFFF:
            raise ValueError("Invalid text")
    if single_line and ("\n" in value or "\r" in value):
        raise ValueError("Text must be a single line")
    return value.strip() or None


class EntryFields(BaseModel):
    model_config = ConfigDict(extra="forbid")
    start_label: str | None = Field(default=None, max_length=500)
    end_label: str | None = Field(default=None, max_length=500)
    distance_km: Decimal | None = Field(default=None, ge=0, le=MAX_DISTANCE, decimal_places=3)
    driver_id: UUID | None = None
    purpose: str | None = Field(default=None, max_length=200)
    description: str | None = Field(default=None, max_length=2000)

    @field_validator("start_label", "end_label", "purpose")
    @classmethod
    def single_line(cls, value):
        return _clean(value, single_line=True)

    @field_validator("description")
    @classmethod
    def multi_line(cls, value):
        return _clean(value, single_line=False)


class TimedFields(EntryFields):
    day: date | None = None
    start_time: str | None = None
    end_time: str | None = None
    vehicle_id: UUID | None = None

    @field_validator("start_time", "end_time")
    @classmethod
    def clock(cls, value):
        if value is not None and not TIME.match(value):
            raise ValueError("Use HH:MM")
        return value


class ManualEntryCreate(TimedFields):
    day: date
    vehicle_id: UUID


class EntryPatch(TimedFields):
    version: int = Field(strict=True, ge=1, le=2147483646)

    @model_validator(mode="after")
    def has_changes(self):
        if not (self.model_fields_set - {"version"}):
            raise ValueError("At least one field is required")
        return self


class ExclusionBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    version: int = Field(strict=True, ge=1, le=2147483646)
    reason: str | None = Field(default=None, max_length=500)

    @field_validator("reason")
    @classmethod
    def clean_reason(cls, value):
        return _clean(value, single_line=True)


def month_window(month: str) -> tuple[datetime, datetime]:
    match = MONTH.match(month)
    if not match:
        raise ApiError(422, "VALIDATION_ERROR", "Podaj miesiąc w formacie RRRR-MM")
    year, number = int(match.group(1)), int(match.group(2))
    # The next month must exist too: 9999-12 would need year 10000.
    if not MIN_YEAR <= year <= MAX_YEAR:
        raise ApiError(422, "VALIDATION_ERROR", f"Podaj rok z zakresu {MIN_YEAR}–{MAX_YEAR}")
    first = date(year, number, 1)
    last = (date(year + number // 12, number % 12 + 1, 1)) - timedelta(days=1)
    return calendar_window(first, last)


def local_instant(day: date, clock: str | None) -> datetime:
    hour, minute = (int(part) for part in (clock or "00:00").split(":"))
    return datetime.combine(day, time(hour, minute), tzinfo=WARSAW)


def _source(request: Request) -> str:
    return account_key(request.app.state.settings.webfleet_account)


def _vehicle(session, source, vehicle_id, *, lock=False) -> Vehicle:
    statement = select(Vehicle).where(Vehicle.id == vehicle_id, Vehicle.source_account == source)
    if lock:
        statement = statement.with_for_update().execution_options(populate_existing=True)
    vehicle = session.scalar(statement)
    if vehicle is None:
        raise ApiError(404, "NOT_FOUND", "Pojazd nie istnieje")
    return vehicle


def _check_driver(session, source, vehicle: Vehicle, driver_id: UUID) -> Driver:
    """Same rule as the trip annotation (SCRUM-70): active driver, no confirmed mismatch."""
    driver = session.scalar(
        select(Driver)
        .where(Driver.id == driver_id, Driver.source_account == source)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if driver is None or not driver.active:
        raise ApiError(404, "NOT_FOUND", "Wybrany kierowca jest niedostępny")
    categories = list(
        session.scalars(
            select(DriverCategory.category).where(DriverCategory.driver_id == driver.id)
        ).all()
    )
    verdict = evaluate_driver_vehicle(categories, vehicle)
    if verdict["status"] == "incompatible":
        raise ApiError(409, "LICENSE_INCOMPATIBLE", verdict["message"])
    return driver


def _effective(trip: Trip, annotation: TripAnnotation | None) -> dict:
    corrected = annotation is not None and trip.origin == "webfleet"
    return {
        "start_label": (annotation.start_label if corrected and annotation.start_label else None)
        or trip.start_address,
        "end_label": (annotation.end_label if corrected and annotation.end_label else None)
        or trip.end_address,
        "distance_km": annotation.distance_km
        if corrected and annotation.distance_km is not None
        else trip.distance_km,
        "driver_id": (annotation.driver_id if annotation else None) or trip.driver_id,
    }


def _snapshot(trip: Trip, annotation: TripAnnotation | None) -> dict:
    effective = _effective(trip, annotation)
    return {
        "origin": trip.origin,
        "vehicle_id": str(trip.vehicle_id),
        "start_at": aware(trip.start_at).isoformat(),
        "end_at": aware(trip.end_at).isoformat() if trip.end_at else None,
        "start_label": effective["start_label"],
        "end_label": effective["end_label"],
        "distance_km": str(effective["distance_km"])
        if effective["distance_km"] is not None
        else None,
        "driver_id": str(effective["driver_id"]) if effective["driver_id"] else None,
        "purpose": annotation.purpose if annotation else None,
        "description": annotation.description if annotation else None,
        "excluded": bool(annotation and annotation.excluded_at),
        "excluded_reason": annotation.excluded_reason if annotation else None,
        "version": annotation.version if annotation else 1,
    }


def _missing(effective: dict, purpose: str | None) -> list[str]:
    missing = []
    if not effective["driver_id"]:
        missing.append("driver")
    if not (purpose or "").strip():
        missing.append("purpose")
    if effective["distance_km"] is None:
        missing.append("distance")
    return missing


def entry_payload(
    session, trip, annotation, vehicle, *, users=None, drivers=None, continuity=None, movable=None
) -> dict:
    effective = _effective(trip, annotation)
    driver = None
    if effective["driver_id"]:
        driver = (drivers or {}).get(effective["driver_id"]) or session.get(
            Driver, effective["driver_id"]
        )

    def user_name(user_id):
        if not user_id:
            return None
        user = (users or {}).get(user_id) or session.get(User, user_id)
        return user.display_name if user else None

    purpose = annotation.purpose if annotation else None
    missing = _missing(effective, purpose)
    corrected = (
        trip.origin == "webfleet"
        and annotation is not None
        and any(
            value is not None
            for value in (annotation.start_label, annotation.end_label, annotation.distance_km)
        )
    )
    start_local = aware(trip.start_at).astimezone(WARSAW)
    return {
        "id": str(trip.id),
        "origin": trip.origin,
        "day": start_local.date().isoformat(),
        "start_at": aware(trip.start_at).isoformat(),
        "start_time_known": trip.start_time_known,
        "end_at": aware(trip.end_at).isoformat() if trip.end_at else None,
        "start_label": effective["start_label"],
        "end_label": effective["end_label"],
        "distance_km": float(effective["distance_km"])
        if effective["distance_km"] is not None
        else None,
        "source": {
            "start_address": trip.start_address,
            "end_address": trip.end_address,
            "distance_km": float(trip.distance_km) if trip.distance_km is not None else None,
        }
        if trip.origin == "webfleet"
        else None,
        "corrected": corrected,
        "driver": {
            "id": str(driver.id),
            "display_name": driver.display_name,
            "active": driver.active,
        }
        if driver
        else None,
        "purpose": purpose,
        "description": annotation.description if annotation else None,
        "excluded": {
            "at": aware(annotation.excluded_at).isoformat(),
            "reason": annotation.excluded_reason,
            "by": user_name(annotation.excluded_by),
        }
        if annotation and annotation.excluded_at
        else None,
        "missing": missing,
        "complete": not missing and (effective["distance_km"] or 0) > 0,
        "vehicle": {
            "id": str(vehicle.id),
            "name": vehicle.name,
            "license_plate": vehicle.license_plate,
            "photo_version": vehicle.photo_version,
            "archived": vehicle.archived,
        },
        "version": annotation.version if annotation else 1,
        "updated_at": aware(annotation.updated_at).isoformat() if annotation else None,
        "updated_by": user_name(annotation.updated_by) if annotation else None,
        # SCRUM-72: only the monthly list computes neighbours; single-entry replies do not.
        "continuity": continuity,
        # Whether one keyboard step up/down is possible in the full order (sort "Kolejność").
        "movable": movable,
    }


@router.get("/ledger", dependencies=[Depends(current_user)])
def ledger(
    request: Request,
    session: SessionDep,
    month: str,
    vehicle_id: UUID | None = None,
    q: Annotated[str, Query(max_length=100)] = "",
    sort: Literal["order", "newest", "oldest", "longest", "shortest"] = "order",
    excluded: bool = False,
    page: Annotated[int, Query(ge=1, le=100_000)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 25,
):
    source = _source(request)
    lower, upper = month_window(month)
    if vehicle_id:
        _vehicle(session, source, vehicle_id)
    distance, start_label, end_label = effective_columns()
    driver_id = func.coalesce(TripAnnotation.driver_id, Trip.driver_id)
    driver = aliased(Driver)
    has_purpose = func.length(func.trim(func.coalesce(TripAnnotation.purpose, ""))) > 0
    conditions = [
        Vehicle.source_account == source,
        Trip.start_at >= lower,
        Trip.start_at < upper,
        Trip.withdrawn_at.is_(None),
    ]
    if vehicle_id:
        conditions.append(Trip.vehicle_id == vehicle_id)
    needle = q.strip().lower()
    if needle:
        pattern = f"%{needle}%"
        conditions.append(
            or_(
                *(
                    func.lower(func.coalesce(column, "")).like(pattern)
                    for column in (
                        start_label,
                        end_label,
                        TripAnnotation.purpose,
                        Vehicle.name,
                        Vehicle.license_plate,
                        driver.display_name,
                    )
                )
            )
        )
    base = (
        select(Trip, TripAnnotation, Vehicle)
        .select_from(Trip)
        .join(Vehicle, Vehicle.id == Trip.vehicle_id)
        .outerjoin(TripAnnotation, TripAnnotation.trip_id == Trip.id)
        .outerjoin(driver, driver.id == driver_id)
        .where(*conditions)
    )
    active = TripAnnotation.excluded_at.is_(None)
    listed = base.where(TripAnnotation.excluded_at.is_not(None) if excluded else active)
    total = session.scalar(select(func.count()).select_from(listed.subquery()))
    order = {
        "order": (Trip.start_at.asc(), Trip.id),
        "oldest": (Trip.start_at.asc(), Trip.id),
        "newest": (Trip.start_at.desc(), Trip.id),
        "longest": (distance.is_(None), distance.desc(), Trip.start_at.asc(), Trip.id),
        "shortest": (distance.is_(None), distance.asc(), Trip.start_at.asc(), Trip.id),
    }[sort]
    # One read of the vehicle's saved order: the listed order and the returned version both
    # come from it, so a save by another session in between cannot pair them wrongly.
    snapshot = stored_orders(session, month, [vehicle_id]) if vehicle_id else None
    full_order = None
    if sort == "order":
        # SCRUM-72: the shared order of each vehicle-month, hidden and paged entries included;
        # vehicles follow each other by name, entries by their saved position.
        keys = session.execute(
            listed.with_only_columns(Trip.id, Trip.vehicle_id, Vehicle.name, Vehicle.license_plate)
        ).all()
        full_order = ordered_month(
            session, source, month, lower, upper, {key[1] for key in keys}, orders=snapshot
        )
        rank = {row.id: index for rows in full_order.values() for index, row in enumerate(rows)}
        keys.sort(
            key=lambda key: (
                (key[2] or "").casefold(),
                key[3] or "",
                str(key[1]),
                rank.get(key[0], 0),
            )
        )
        page_ids = [key[0] for key in keys[(page - 1) * page_size : page * page_size]]
        fetched = (
            {row[0].id: row for row in session.execute(listed.where(Trip.id.in_(page_ids)))}
            if page_ids
            else {}
        )
        rows = [fetched[ident] for ident in page_ids if ident in fetched]
    else:
        rows = list(
            session.execute(listed.order_by(*order).offset((page - 1) * page_size).limit(page_size))
        )
    continuity = _page_continuity(
        session, source, month, lower, upper, {row[2].id for row in rows}, full_order, snapshot
    )
    # Move directions follow the full active order, not the filtered or paged list.
    edges = None
    if sort == "order" and vehicle_id and full_order is not None:
        active_ids = [row.id for row in full_order.get(vehicle_id, []) if not row.excluded]
        edges = (active_ids[0], active_ids[-1]) if active_ids else None
    items = [
        entry_payload(
            session,
            trip,
            annotation,
            vehicle,
            continuity=continuity.get(trip.id),
            movable=(
                {"up": trip.id != edges[0], "down": trip.id != edges[1]}
                if edges and (annotation is None or annotation.excluded_at is None)
                else None
            ),
        )
        for trip, annotation, vehicle in rows
    ]
    # Month tiles cover every active entry of the filters, not only this page.
    complete = and_(driver_id.is_not(None), has_purpose, distance.is_not(None), distance > 0)
    stats = base.add_columns(
        distance.label("ledger_distance"),
        complete.label("ledger_complete"),
        driver_id.label("ledger_driver"),
        has_purpose.label("ledger_has_purpose"),
        active.label("ledger_active"),
    ).subquery()
    summary = session.execute(
        select(
            func.count().filter(stats.c.ledger_active),
            func.coalesce(
                func.sum(stats.c.ledger_distance).filter(
                    stats.c.ledger_active, stats.c.ledger_complete
                ),
                0,
            ),
            func.count().filter(stats.c.ledger_active, stats.c.ledger_driver.is_(None)),
            func.count().filter(stats.c.ledger_active, ~stats.c.ledger_has_purpose),
            func.count().filter(stats.c.ledger_active, stats.c.ledger_distance.is_(None)),
            func.count().filter(~stats.c.ledger_active),
        ).select_from(stats)
    ).one()
    return {
        "items": items,
        "total": total,
        "page": page,
        "page_size": page_size,
        "month": month,
        "order": (
            {
                "vehicle_id": str(vehicle_id),
                "version": getattr(snapshot.get(vehicle_id), "version", 0),
            }
            if vehicle_id
            else None
        ),
        "summary": {
            "trips": summary[0],
            "complete_km": float(summary[1]),
            "missing_driver": summary[2],
            "missing_purpose": summary[3],
            "missing_distance": summary[4],
            "excluded": summary[5],
        },
    }


def previous_month(month: str) -> str:
    year, number = int(month[:4]), int(month[5:7])
    return f"{year - 1}-12" if number == 1 else f"{year}-{number - 1:02d}"


def _page_continuity(
    session, source, month, lower, upper, vehicle_ids, full_order=None, orders=None
):
    """Neighbours of the listed entries in the whole month and the end of the previous one."""
    if not vehicle_ids:
        return {}
    ordered = (
        {vehicle: full_order[vehicle] for vehicle in vehicle_ids if vehicle in full_order}
        if full_order is not None
        else ordered_month(session, source, month, lower, upper, vehicle_ids, orders=orders)
    )
    try:
        prior_month = previous_month(month)
        prior_lower, prior_upper = month_window(prior_month)
        prior = ordered_month(session, source, prior_month, prior_lower, prior_upper, vehicle_ids)
    except ApiError:
        prior = {}
    # The previous month keeps its saved order; after a longer break (no active entry in
    # it) the latest active entry of any earlier month is the neighbour.
    gaps = {vehicle for vehicle in ordered if last_active(prior.get(vehicle, [])) is None}
    earlier = last_before(session, source, lower, gaps) if gaps else {}
    result: dict = {}
    for vehicle, rows in ordered.items():
        before = last_active(prior.get(vehicle, [])) or earlier.get(vehicle)
        result.update(continuity_map(rows, before))
    return result


class OrderMove(BaseModel):
    """Move one entry before/after another (drag) or one active step up/down (keyboard)."""

    model_config = ConfigDict(extra="forbid")
    vehicle_id: UUID
    month: str
    version: int = Field(ge=0)
    trip_id: UUID
    target_id: UUID | None = None
    place: Literal["before", "after"] = "before"
    step: Literal[-1, 1] | None = None

    @model_validator(mode="after")
    def one_move(self):
        if (self.target_id is None) == (self.step is None):
            raise ValueError("Podaj wpis docelowy albo krok przesunięcia")
        if self.target_id == self.trip_id:
            raise ValueError("Wpis nie może być swoim celem")
        return self


@router.post("/ledger/order", dependencies=[Depends(check_origin)])
def move_entry(body: OrderMove, request: Request, session: SessionDep, user: EditorDep):
    source = _source(request)
    lower, upper = month_window(body.month)
    # Canonical lock order: Vehicle -> TripLedgerOrder; the vehicle lock also serialises
    # the first save of a month that has no order row yet.
    vehicle = _vehicle(session, source, body.vehicle_id, lock=True)
    order = stored_orders(session, body.month, [vehicle.id], lock=True).get(vehicle.id)
    if body.version != (order.version if order else 0):
        raise ApiError(
            409, "VERSION_CONFLICT", "Kolejność tras zmieniła się w międzyczasie. Odśwież listę."
        )
    items = apply_order(
        month_rows(session, source, lower, upper, [vehicle.id]).get(vehicle.id, []),
        order.trip_ids if order else None,
    )
    ids = [row.id for row in items]
    if body.trip_id not in ids or (body.target_id is not None and body.target_id not in ids):
        raise ApiError(
            409,
            "VERSION_CONFLICT",
            "Wpis nie należy już do tego pojazdu i miesiąca. Odśwież listę.",
        )
    old_index = ids.index(body.trip_id)
    moving = items[old_index]
    if moving.excluded:
        raise ApiError(409, "ENTRY_EXCLUDED", "Wyłączony wpis zachowuje swoje miejsce")
    if body.target_id is not None and items[ids.index(body.target_id)].excluded:
        # Excluded entries are hidden from the active list, so they are never a drop target.
        raise ApiError(
            409, "ENTRY_EXCLUDED", "Nie można przenieść wpisu względem wyłączonego wpisu"
        )
    if body.step is not None:
        active = [index for index, row in enumerate(items) if not row.excluded]
        position = active.index(old_index) + body.step
        if not 0 <= position < len(active):
            raise ApiError(409, "STATE_UNCHANGED", "Wpis jest już na skraju listy")
        target, place = items[active[position]].id, "before" if body.step < 0 else "after"
    else:
        target, place = body.target_id, body.place
    remaining = [row for row in items if row.id != body.trip_id]
    index = [row.id for row in remaining].index(target)
    remaining.insert(index if place == "before" else index + 1, moving)
    new_ids = [row.id for row in remaining]
    if new_ids == ids:
        raise ApiError(409, "STATE_UNCHANGED", "Kolejność się nie zmieniła")
    now = now_utc()
    stored = [str(ident) for ident in new_ids]
    if order is None:
        order = TripLedgerOrder(
            vehicle_id=vehicle.id,
            month=body.month,
            trip_ids=stored,
            version=1,
            updated_by=user.id,
            updated_at=now,
        )
        session.add(order)
    else:
        order.trip_ids = stored
        order.version += 1
        order.updated_by = user.id
        order.updated_at = now
    record_audit_event(
        session,
        entity_type="trip_annotation",
        entity_id=body.trip_id,
        vehicle_id=vehicle.id,
        operation="trip.entry_reordered",
        actor_id=user.id,
        source_account=source,
        changes={"position": {"before": old_index + 1, "after": new_ids.index(body.trip_id) + 1}},
        request=request,
        occurred_at=now,
    )
    session.commit()
    return {"vehicle_id": str(vehicle.id), "month": body.month, "version": order.version}


def _probe_entry(session, source, trip_id) -> Trip:
    probe = session.scalar(
        select(Trip)
        .join(Vehicle, Vehicle.id == Trip.vehicle_id)
        .where(Trip.id == trip_id, Vehicle.source_account == source)
    )
    if probe is None:
        raise ApiError(404, "NOT_FOUND", "Wpis ewidencji nie istnieje")
    return probe


def _locked_entry(session, source, trip_id):
    probe = _probe_entry(session, source, trip_id)
    # Canonical lock order: Vehicle -> Driver -> Trip -> TripAnnotation.
    vehicle = _vehicle(session, source, probe.vehicle_id, lock=True)
    return probe, vehicle


def _lock_trip(session, trip_id):
    trip = session.scalar(
        select(Trip)
        .where(Trip.id == trip_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    annotation = session.scalar(
        select(TripAnnotation)
        .where(TripAnnotation.trip_id == trip_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    return trip, annotation


def _audit(session, request, user, trip, operation, before, after, now):
    record_audit_event(
        session,
        entity_type="trip_annotation",
        entity_id=trip.id,
        vehicle_id=trip.vehicle_id,
        operation=operation,
        actor_id=user.id,
        source_account=_source(request),
        changes=build_diff("trip_annotation", before, after),
        request=request,
        occurred_at=now,
    )


@router.post("/manual", status_code=201, dependencies=[Depends(check_origin)])
def create_manual_entry(
    body: ManualEntryCreate, request: Request, session: SessionDep, user: EditorDep
):
    source = _source(request)
    vehicle = _vehicle(session, source, body.vehicle_id, lock=True)
    if vehicle.archived:
        raise ApiError(409, "VEHICLE_ARCHIVED", "Przywróć pojazd przed dodaniem wpisu")
    driver = _check_driver(session, source, vehicle, body.driver_id) if body.driver_id else None
    start_at = local_instant(body.day, body.start_time)
    end_at = local_instant(body.day, body.end_time) if body.end_time else None
    if end_at is not None and end_at < start_at:
        raise ApiError(422, "VALIDATION_ERROR", "Koniec przejazdu nie może być przed początkiem")
    now = now_utc()
    trip = Trip(
        vehicle_id=vehicle.id,
        external_uid=f"manual:{uuid4()}",
        origin="manual",
        start_at=start_at,
        end_at=end_at,
        distance_km=body.distance_km,
        start_address=body.start_label,
        end_address=body.end_label,
        start_time_known=body.start_time is not None,
    )
    session.add(trip)
    session.flush()
    annotation = TripAnnotation(
        trip_id=trip.id,
        driver_id=driver.id if driver else None,
        purpose=body.purpose,
        description=body.description,
        version=2,
        updated_by=user.id,
        updated_at=now,
    )
    session.add(annotation)
    session.flush()
    _audit(
        session, request, user, trip, "trip.manual_created", {}, _snapshot(trip, annotation), now
    )
    session.commit()
    return entry_payload(session, trip, annotation, vehicle)


@router.patch("/{trip_id}/entry", dependencies=[Depends(check_origin)])
def update_entry(
    trip_id: UUID, body: EntryPatch, request: Request, session: SessionDep, user: EditorDep
):
    source = _source(request)
    probe = _probe_entry(session, source, trip_id)
    fields = body.model_fields_set - {"version"}
    if probe.origin == "webfleet" and fields & {"day", "start_time", "end_time", "vehicle_id"}:
        raise ApiError(
            422,
            "SOURCE_FIELD_READ_ONLY",
            "Data, godziny i pojazd przejazdu WEBFLEET pochodzą ze źródła i nie podlegają edycji",
        )
    # Both vehicles are locked in one fixed order (UUID) before Driver/Trip/TripAnnotation,
    # so A->B and B->A moves of different entries cannot deadlock each other.
    wanted = {probe.vehicle_id}
    if "vehicle_id" in fields and body.vehicle_id:
        wanted.add(body.vehicle_id)
    locked = {ident: _vehicle(session, source, ident, lock=True) for ident in sorted(wanted)}
    vehicle = locked[probe.vehicle_id]
    target = locked.get(body.vehicle_id, vehicle) if "vehicle_id" in fields else vehicle
    if target is not vehicle and target.archived:
        raise ApiError(409, "VEHICLE_ARCHIVED", "Wybrany pojazd jest w archiwum")
    trip, annotation = _lock_trip(session, trip_id)
    if trip is None or trip.vehicle_id != probe.vehicle_id:
        # Moved by someone else between the probe and the locks.
        raise ApiError(409, "VERSION_CONFLICT", "Wpis został zmieniony. Odczytaj bieżącą wersję")
    version = annotation.version if annotation else 1
    if body.version != version:
        raise ApiError(409, "VERSION_CONFLICT", "Wpis został zmieniony. Odczytaj bieżącą wersję")
    if annotation is not None and annotation.excluded_at is not None:
        raise ApiError(
            409, "ENTRY_EXCLUDED", "Wpis jest wyłączony z ewidencji. Najpierw go przywróć"
        )
    current_driver = (annotation.driver_id if annotation else None) or trip.driver_id
    vehicle_changes = target.id != trip.vehicle_id
    if (
        "driver_id" in fields
        and body.driver_id
        and (body.driver_id != current_driver or vehicle_changes)
    ):
        _check_driver(session, source, target, body.driver_id)
    elif vehicle_changes and current_driver:
        _check_driver(session, source, target, current_driver)
    before = _snapshot(trip, annotation)
    now = now_utc()
    if annotation is None:
        annotation = TripAnnotation(trip_id=trip.id)
        session.add(annotation)
    if trip.origin == "manual":
        day = body.day or aware(trip.start_at).astimezone(WARSAW).date()
        start_clock = (
            body.start_time
            if "start_time" in fields
            else aware(trip.start_at).astimezone(WARSAW).strftime("%H:%M")
        )
        if "start_time" in fields:
            trip.start_time_known = body.start_time is not None
        elif not trip.start_time_known:
            start_clock = None
        trip.start_at = local_instant(day, start_clock)
        if "end_time" in fields or "day" in fields:
            end_clock = (
                body.end_time
                if "end_time" in fields
                else (
                    aware(trip.end_at).astimezone(WARSAW).strftime("%H:%M") if trip.end_at else None
                )
            )
            trip.end_at = local_instant(day, end_clock) if end_clock else None
        if trip.end_at is not None and aware(trip.end_at) < aware(trip.start_at):
            raise ApiError(
                422, "VALIDATION_ERROR", "Koniec przejazdu nie może być przed początkiem"
            )
        trip.vehicle_id = target.id
        for field, column in (
            ("start_label", "start_address"),
            ("end_label", "end_address"),
            ("distance_km", "distance_km"),
        ):
            if field in fields:
                setattr(trip, column, getattr(body, field))
    else:
        # A WEBFLEET row stays raw; an empty value removes the local correction.
        for field in ("start_label", "end_label", "distance_km"):
            if field in fields:
                setattr(annotation, field, getattr(body, field))
    for field in ("purpose", "description", "driver_id"):
        if field in fields:
            setattr(annotation, field, getattr(body, field))
    annotation.version = version + 1
    annotation.updated_by = user.id
    annotation.updated_at = now
    session.flush()
    _audit(
        session, request, user, trip, "trip.entry_updated", before, _snapshot(trip, annotation), now
    )
    session.commit()
    return entry_payload(session, trip, annotation, session.get(Vehicle, trip.vehicle_id))


def _set_exclusion(trip_id, body, request, session, user, *, exclude: bool):
    source = _source(request)
    _locked_entry(session, source, trip_id)
    trip, annotation = _lock_trip(session, trip_id)
    version = annotation.version if annotation else 1
    if body.version != version:
        raise ApiError(409, "VERSION_CONFLICT", "Wpis został zmieniony. Odczytaj bieżącą wersję")
    if exclude and not body.reason:
        raise ApiError(422, "REASON_REQUIRED", "Podaj powód wyłączenia wpisu z ewidencji")
    is_excluded = bool(annotation and annotation.excluded_at)
    if is_excluded == exclude:
        raise ApiError(409, "STATE_UNCHANGED", "Wpis ma już ten stan")
    before = _snapshot(trip, annotation)
    now = now_utc()
    if annotation is None:
        annotation = TripAnnotation(trip_id=trip.id)
        session.add(annotation)
    annotation.excluded_at = now if exclude else None
    annotation.excluded_by = user.id if exclude else None
    annotation.excluded_reason = body.reason if exclude else None
    annotation.version = version + 1
    annotation.updated_by = user.id
    annotation.updated_at = now
    session.flush()
    operation = "trip.entry_excluded" if exclude else "trip.entry_restored"
    _audit(session, request, user, trip, operation, before, _snapshot(trip, annotation), now)
    session.commit()
    return entry_payload(session, trip, annotation, session.get(Vehicle, trip.vehicle_id))


@router.post("/{trip_id}/exclude", dependencies=[Depends(check_origin)])
def exclude_entry(
    trip_id: UUID, body: ExclusionBody, request: Request, session: SessionDep, user: EditorDep
):
    return _set_exclusion(trip_id, body, request, session, user, exclude=True)


@router.post("/{trip_id}/restore", dependencies=[Depends(check_origin)])
def restore_entry(
    trip_id: UUID, body: ExclusionBody, request: Request, session: SessionDep, user: EditorDep
):
    return _set_exclusion(trip_id, body, request, session, user, exclude=False)


@router.get("/{trip_id}/entry", dependencies=[Depends(current_user)])
def read_entry(trip_id: UUID, request: Request, session: SessionDep):
    """Current version of one entry by its id, independent of list filters (conflicts)."""
    source = _source(request)
    trip = _probe_entry(session, source, trip_id)
    if trip.withdrawn_at is not None:
        raise ApiError(404, "NOT_FOUND", "Wpis ewidencji nie istnieje")
    vehicle = _vehicle(session, source, trip.vehicle_id)
    annotation = session.get(TripAnnotation, trip.id)
    return entry_payload(session, trip, annotation, vehicle)
