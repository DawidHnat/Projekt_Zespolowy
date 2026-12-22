"""SCRUM-50: Fleet reports over persisted trip/stop history with filter-consistent CSV export."""

from __future__ import annotations

import csv
import io
from collections import defaultdict
from datetime import date
from decimal import Decimal
from typing import Literal
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import ApiError
from app.core.models import Driver, Vehicle
from app.modules.auth.service import aware
from app.modules.trips.models import Trip, TripAnnotation, TripStop
from app.modules.trips.service import WARSAW, calendar_window

MAX_EXPORT_ROWS = 5000
FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")

ReportSort = Literal[
    "vehicle_name",
    "distance_km",
    "trip_count",
    "driving_seconds",
    "stop_seconds",
    "active_days",
]
SortOrder = Literal["asc", "desc"]


def neutralize_csv_cell(value: object) -> str:
    """Prevent spreadsheet formula execution on untrusted text values."""
    if value is None:
        return ""
    text = str(value)
    if not text:
        return ""
    stripped = text.lstrip(" ")
    if text[0] in FORMULA_PREFIXES or (stripped and stripped[0] in FORMULA_PREFIXES):
        return f"'{text}"
    return text


def _sort_key(item: dict, sort: ReportSort, reverse: bool):
    if sort == "vehicle_name":
        return (item["vehicle_name"].casefold(), item["vehicle_id"])
    value = item[sort]
    if value is None:
        return (1, 0, item["vehicle_name"].casefold())
    numeric = -value if reverse else value
    return (0, numeric, item["vehicle_name"].casefold())


def _collect_fleet_rows(
    session: Session,
    source: str,
    from_day: date,
    through: date,
    *,
    vehicle_id: UUID | None = None,
    driver_id: UUID | None = None,
    sort: ReportSort = "distance_km",
    order: SortOrder = "desc",
) -> tuple[list[dict], dict]:
    lower, upper = calendar_window(from_day, through)

    vehicle_stmt = select(Vehicle).where(Vehicle.source_account == source)
    if vehicle_id is not None:
        vehicle_stmt = vehicle_stmt.where(Vehicle.id == vehicle_id)
    vehicles = session.scalars(vehicle_stmt).all()
    if vehicle_id is not None and not vehicles:
        raise ApiError(404, "NOT_FOUND", "Wybrany pojazd nie istnieje")

    if driver_id is not None:
        driver_exists = session.scalar(
            select(Driver.id).where(Driver.id == driver_id, Driver.source_account == source)
        )
        if driver_exists is None:
            raise ApiError(404, "NOT_FOUND", "Wybrany kierowca nie istnieje")

    if not vehicles:
        empty_summary = {
            "total_vehicles": 0,
            "distance_km": None,
            "trip_count": 0,
            "driving_seconds": None,
            "stop_seconds": None,
            "active_days": 0,
            "missing_distance": 0,
        }
        return [], empty_summary

    vehicle_map = {v.id: v for v in vehicles}
    vehicle_ids = list(vehicle_map.keys())
    driver_names = {
        row.id: row.display_name
        for row in session.execute(
            select(Driver.id, Driver.display_name).where(Driver.source_account == source)
        )
    }

    trip_rows = session.execute(
        select(Trip, TripAnnotation)
        .outerjoin(TripAnnotation, TripAnnotation.trip_id == Trip.id)
        .where(
            Trip.vehicle_id.in_(vehicle_ids),
            Trip.start_at >= lower,
            Trip.start_at < upper,
            Trip.withdrawn_at.is_(None),
        )
    ).all()

    by_vehicle_trips: dict[UUID, list[tuple[Trip, TripAnnotation | None]]] = defaultdict(list)
    for trip, ann in trip_rows:
        if ann is not None and ann.excluded_at is not None:
            continue
        effective_driver = ann.driver_id if (ann is not None and ann.driver_id) else trip.driver_id
        if driver_id is not None and effective_driver != driver_id:
            continue
        by_vehicle_trips[trip.vehicle_id].append((trip, ann))

    stops_by_vehicle: dict[UUID, int] = defaultdict(int)
    has_stops_by_vehicle: dict[UUID, bool] = defaultdict(bool)
    if driver_id is None:
        stop_rows = session.execute(
            select(TripStop.vehicle_id, TripStop.duration_seconds).where(
                TripStop.vehicle_id.in_(vehicle_ids),
                TripStop.start_at >= lower,
                TripStop.start_at < upper,
                TripStop.withdrawn_at.is_(None),
            )
        ).all()
        for vid, dur in stop_rows:
            stops_by_vehicle[vid] += int(dur)
            has_stops_by_vehicle[vid] = True

    items: list[dict] = []
    all_distance = Decimal()
    all_known_dist = 0
    all_missing_dist = 0
    all_trips = 0
    all_driving_sec = 0
    all_has_driving = False
    all_stop_sec = 0
    all_has_stops = False
    all_days: set[str] = set()

    for vid, vehicle in vehicle_map.items():
        v_trips = by_vehicle_trips.get(vid, [])
        if driver_id is not None and not v_trips:
            continue
        if vehicle_id is None and not v_trips and not has_stops_by_vehicle.get(vid, False):
            continue

        dist = Decimal()
        known_dist = 0
        missing_dist = 0
        driving_sec = 0
        has_driving = False
        days: set[str] = set()
        seen_drivers: set[str] = set()

        for trip, ann in v_trips:
            eff_dist = (
                ann.distance_km
                if (ann is not None and ann.distance_km is not None)
                else trip.distance_km
            )
            if eff_dist is not None:
                dist += Decimal(eff_dist)
                known_dist += 1
            else:
                missing_dist += 1

            start_utc = aware(trip.start_at)
            days.add(start_utc.astimezone(WARSAW).date().isoformat())
            if trip.end_at is not None and trip.start_time_known:
                end_utc = aware(trip.end_at)
                delta = int((end_utc - start_utc).total_seconds())
                if delta >= 0:
                    driving_sec += delta
                    has_driving = True

            eff_driver = ann.driver_id if (ann is not None and ann.driver_id) else trip.driver_id
            if eff_driver is not None and eff_driver in driver_names:
                seen_drivers.add(driver_names[eff_driver])

        stop_val: int | None = None
        if driver_id is None and has_stops_by_vehicle.get(vid, False):
            stop_val = stops_by_vehicle[vid]
            all_stop_sec += stop_val
            all_has_stops = True

        trip_count = len(v_trips)
        all_trips += trip_count
        all_known_dist += known_dist
        all_missing_dist += missing_dist
        all_distance += dist
        all_days.update(days)
        if has_driving:
            all_driving_sec += driving_sec
            all_has_driving = True

        items.append(
            {
                "vehicle_id": str(vid),
                "vehicle_name": vehicle.name,
                "license_plate": vehicle.license_plate,
                "distance_km": float(dist) if known_dist else None,
                "trip_count": trip_count,
                "driving_seconds": driving_sec if has_driving else None,
                "stop_seconds": stop_val,
                "active_days": len(days),
                "missing_distance": missing_dist,
                "drivers": sorted(seen_drivers, key=str.casefold),
            }
        )

    reverse = order == "desc"
    if sort == "vehicle_name":
        items.sort(
            key=lambda it: (it["vehicle_name"].casefold(), it["vehicle_id"]), reverse=reverse
        )
    else:
        items.sort(key=lambda it: _sort_key(it, sort, reverse))

    summary = {
        "total_vehicles": len(items),
        "distance_km": float(all_distance) if all_known_dist else None,
        "trip_count": all_trips,
        "driving_seconds": all_driving_sec if all_has_driving else None,
        "stop_seconds": all_stop_sec if all_has_stops else None,
        "active_days": len(all_days),
        "missing_distance": all_missing_dist,
    }
    return items, summary


def build_fleet_report(
    session: Session,
    source: str,
    from_day: date,
    through: date,
    *,
    vehicle_id: UUID | None = None,
    driver_id: UUID | None = None,
    sort: ReportSort = "distance_km",
    order: SortOrder = "desc",
    page: int = 1,
    page_size: int = 25,
) -> dict:
    items, summary = _collect_fleet_rows(
        session,
        source,
        from_day,
        through,
        vehicle_id=vehicle_id,
        driver_id=driver_id,
        sort=sort,
        order=order,
    )
    total = len(items)
    start = (page - 1) * page_size
    page_items = items[start : start + page_size]
    return {
        "timezone": WARSAW.key,
        "from_day": from_day.isoformat(),
        "through": through.isoformat(),
        "filters": {
            "vehicle_id": str(vehicle_id) if vehicle_id else None,
            "driver_id": str(driver_id) if driver_id else None,
        },
        "sort": sort,
        "order": order,
        "page": page,
        "page_size": page_size,
        "total": total,
        "summary": summary,
        "items": page_items,
    }


def export_fleet_report_csv(
    session: Session,
    source: str,
    from_day: date,
    through: date,
    *,
    vehicle_id: UUID | None = None,
    driver_id: UUID | None = None,
    sort: ReportSort = "distance_km",
    order: SortOrder = "desc",
) -> bytes:
    items, _ = _collect_fleet_rows(
        session,
        source,
        from_day,
        through,
        vehicle_id=vehicle_id,
        driver_id=driver_id,
        sort=sort,
        order=order,
    )
    if len(items) > MAX_EXPORT_ROWS:
        raise ApiError(
            422,
            "EXPORT_LIMIT_EXCEEDED",
            f"Eksport przekracza limit {MAX_EXPORT_ROWS} wierszy; zawęź zakres lub filtry",
        )

    buf = io.StringIO(newline="")
    writer = csv.writer(buf, delimiter=",", quoting=csv.QUOTE_MINIMAL)
    writer.writerow(
        [
            "Pojazd",
            "Numer rejestracyjny",
            "Okres od (Europe/Warsaw)",
            "Okres do (Europe/Warsaw)",
            "Dystans [km]",
            "Liczba przejazdów",
            "Czas jazdy [min]",
            "Czas postoju [min]",
            "Dni z przejazdem",
            "Przejazdy bez dystansu",
            "Kierowcy",
        ]
    )
    for item in items:
        distance_str = "" if item["distance_km"] is None else f"{item['distance_km']:.3f}"
        driving_min = (
            "" if item["driving_seconds"] is None else f"{item['driving_seconds'] / 60:.1f}"
        )
        stop_min = "" if item["stop_seconds"] is None else f"{item['stop_seconds'] / 60:.1f}"
        writer.writerow(
            [
                neutralize_csv_cell(item["vehicle_name"]),
                neutralize_csv_cell(item["license_plate"] or ""),
                from_day.isoformat(),
                through.isoformat(),
                distance_str,
                str(item["trip_count"]),
                driving_min,
                stop_min,
                str(item["active_days"]),
                str(item["missing_distance"]),
                neutralize_csv_cell(", ".join(item["drivers"])),
            ]
        )
    return ("\ufeff" + buf.getvalue()).encode("utf-8")
