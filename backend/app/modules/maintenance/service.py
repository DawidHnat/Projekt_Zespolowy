from datetime import UTC, datetime, time, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

from sqlalchemy import Date, Float, and_, case, cast, func, literal, or_, select

from app.core.models import Measurement, Vehicle
from app.modules.auth.service import aware
from app.modules.maintenance.models import OilPlan

WARSAW = ZoneInfo("Europe/Warsaw")


def calculate(
    last_day, last_km, current_day, current_km, interval_km=Decimal(10000), interval_days=365
):
    """Server equivalent of SCRUM-80, using Decimal and Warsaw calendar dates."""
    remaining_km = (
        None
        if current_km is None or last_km is None or current_km < last_km
        else interval_km - (current_km - last_km)
    )
    remaining_days = None if last_day is None else interval_days - (current_day - last_day).days
    known = [value for value in (remaining_km, remaining_days) if value is not None]
    status = "insufficient_data"
    if any(value < 0 for value in known):
        status = "overdue"
    elif any(value == 0 for value in known):
        status = "due"
    elif len(known) == 2:
        status = "in_time"
    if last_day is None:
        status = "unconfigured"
    return remaining_km, remaining_days, status


def payload(vehicle, measurement, plan, now, stale_seconds):
    today = now.astimezone(WARSAW).date()
    stamp = aware(measurement.position_at) if measurement and measurement.position_at else None
    odometer = measurement.odometer_km if measurement else None
    warning = None
    if odometer is None or stamp is None:
        warning = "missing_odometer"
    elif not now - timedelta(seconds=stale_seconds) <= stamp <= now:
        warning = "stale_odometer"
    elif (
        plan
        and plan.last_day
        and (stamp.astimezone(WARSAW).date() < plan.last_day or odometer < plan.last_odometer_km)
    ):
        warning = "before_service"
    interval_km = plan.interval_km if plan else Decimal(10000)
    interval_days = plan.interval_days if plan else 365
    last_day, last_km = (plan.last_day, plan.last_odometer_km) if plan else (None, None)
    remaining_km, remaining_days, status = calculate(
        last_day, last_km, today, None if warning else odometer, interval_km, interval_days
    )
    return {
        "vehicle_id": str(vehicle.id),
        "name": vehicle.name,
        "license_plate": vehicle.license_plate,
        "version": plan.version if plan else 0,
        "interval_km": float(interval_km),
        "interval_days": interval_days,
        "current_odometer_km": float(odometer) if odometer is not None else None,
        "observed_at": stamp.isoformat() if stamp else None,
        "odometer_warning": warning,
        "last_service_day": last_day.isoformat() if last_day else None,
        "last_service_odometer_km": float(last_km) if last_km is not None else None,
        "next_service_day": (last_day + timedelta(days=interval_days)).isoformat()
        if last_day
        else None,
        "next_service_odometer_km": float(last_km + interval_km) if last_km is not None else None,
        "used_km": float(interval_km - remaining_km) if remaining_km is not None else None,
        "used_days": (today - last_day).days if last_day else None,
        "remaining_km": float(remaining_km) if remaining_km is not None else None,
        "remaining_days": remaining_days,
        "status": status,
    }


def list_page(session, source, stale_seconds, q, status, page, page_size, now=None):
    """Compute ordering/filtering before SQL pagination, across the entire account."""
    now = now or datetime.now(UTC)
    today = now.astimezone(WARSAW).date()
    if session.bind.dialect.name == "postgresql":
        observed_day = cast(func.timezone("Europe/Warsaw", Measurement.position_at), Date)
        days = literal(today, type_=Date) - OilPlan.last_day
        next_day = OilPlan.last_day + OilPlan.interval_days
    else:
        # SQLite exists only for isolated tests; use Warsaw's offset for this date.
        offset = int(datetime.combine(today, time(), WARSAW).utcoffset().total_seconds() // 60)
        observed_day = func.date(Measurement.position_at, f"{offset:+d} minutes")
        days = func.julianday(today.isoformat()) - func.julianday(OilPlan.last_day)
        next_day = func.julianday(OilPlan.last_day) + OilPlan.interval_days
    known_km = and_(
        Measurement.odometer_km.is_not(None),
        Measurement.position_at >= now - timedelta(seconds=stale_seconds),
        Measurement.position_at <= now,
        observed_day >= OilPlan.last_day,
        Measurement.odometer_km >= OilPlan.last_odometer_km,
    )
    km_ratio = case(
        (
            known_km,
            cast(Measurement.odometer_km - OilPlan.last_odometer_km, Float) / OilPlan.interval_km,
        ),
        else_=None,
    )
    day_ratio = cast(days, Float) / OilPlan.interval_days
    ratio = case((or_(km_ratio.is_(None), day_ratio >= km_ratio), day_ratio), else_=km_ratio)
    state = case(
        (OilPlan.last_day.is_(None), "unconfigured"),
        (ratio > 1, "overdue"),
        (ratio == 1, "due"),
        (km_ratio.is_(None), "insufficient_data"),
        else_="in_time",
    )
    query = (
        select(Vehicle, Measurement, OilPlan)
        .outerjoin(Measurement, Measurement.vehicle_id == Vehicle.id)
        .outerjoin(OilPlan, OilPlan.vehicle_id == Vehicle.id)
        .where(Vehicle.source_account == source, Vehicle.active.is_(True))
    )
    if q:
        term = (
            "%" + q.casefold().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
        )
        query = query.where(
            or_(
                Vehicle.search_name.like(term, escape="\\"),
                Vehicle.search_license_plate.like(term, escape="\\"),
            )
        )
    if status:
        query = query.where(state == status)
    total = session.scalar(select(func.count()).select_from(query.subquery()))
    group = case((state.in_(("unconfigured", "insufficient_data")), 1), else_=0)
    query = query.order_by(
        group,
        ratio.desc().nulls_last(),
        next_day.asc().nulls_last(),
        Vehicle.search_name,
        Vehicle.search_license_plate,
        Vehicle.id,
    )
    rows = session.execute(query.offset((page - 1) * page_size).limit(page_size))
    return {
        "items": [payload(*row, now, stale_seconds) for row in rows],
        "total": total,
        "page": page,
        "page_size": page_size,
    }
