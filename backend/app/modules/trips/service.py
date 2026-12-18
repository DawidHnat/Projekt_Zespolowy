from collections import defaultdict
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import select

from app.core.errors import ApiError
from app.modules.auth.service import aware
from app.modules.drivers.compatibility import HISTORICAL_ASSIGNMENT_WARNING
from app.modules.trips.models import Trip, TripFileEntry, TripHistoryDay

WARSAW = ZoneInfo("Europe/Warsaw")


def polish_day(day: date) -> tuple[datetime, datetime]:
    start = datetime.combine(day, time.min, WARSAW)
    end = datetime.combine(day + timedelta(days=1), time.min, WARSAW)
    return start.astimezone(UTC), end.astimezone(UTC)


def calendar_window(first: date, last: date) -> tuple[datetime, datetime]:
    try:
        if not 0 <= (last - first).days < 93:
            raise ValueError
        return polish_day(first)[0], polish_day(last)[1]
    except (OverflowError, ValueError):
        raise ApiError(422, "VALIDATION_ERROR", "Wybierz prawidłowy okres do 93 dni") from None


def report_coverage(session, vehicle_id, lower, upper):
    return report_coverages(session, [vehicle_id], lower, upper)[vehicle_id]


def report_coverages(session, vehicle_ids, lower, upper):
    first = lower.astimezone(WARSAW).date()
    last = (upper - timedelta(microseconds=1)).astimezone(WARSAW).date()
    by_vehicle = defaultdict(list)
    for row in session.scalars(
        select(TripHistoryDay).where(
            TripHistoryDay.vehicle_id.in_(vehicle_ids),
            TripHistoryDay.report_day.between(first, last),
        )
    ):
        by_vehicle[row.vehicle_id].append(row)
    requested = (last - first).days + 1
    result = {
        vehicle_id: coverage_payload(by_vehicle[vehicle_id], requested)
        for vehicle_id in vehicle_ids
    }
    file_days = defaultdict(set)
    file_counts = defaultdict(int)
    for vehicle_id, start_at, external_uid in session.execute(
        select(Trip.vehicle_id, Trip.start_at, Trip.external_uid)
        .join(TripFileEntry)
        .where(
            Trip.vehicle_id.in_(vehicle_ids),
            Trip.start_at >= lower,
            Trip.start_at < upper,
            Trip.withdrawn_at.is_(None),
        )
    ):
        file_days[vehicle_id].add(aware(start_at).astimezone(WARSAW).date().isoformat())
        file_counts[vehicle_id] += 1
        if external_uid.startswith("xlsx:"):
            result[vehicle_id]["state"] = "partial"
    for vehicle_id, count in file_counts.items():
        result[vehicle_id]["file_trips"] = count
        result[vehicle_id]["file_days"] = sorted(file_days[vehicle_id])
    return result


def coverage_payload(rows, requested):
    covered = sorted(row.report_day.isoformat() for row in rows if row.imported_at)
    failed = sorted(row.report_day.isoformat() for row in rows if row.error_code)
    last_success = max((aware(row.imported_at) for row in rows if row.imported_at), default=None)
    state = "unavailable"
    if len(covered) == requested and not failed:
        state = "complete"
    elif covered or failed:
        state = "partial"
    return {
        "basis": "report_end_day",
        "state": state,
        "requested_days": requested,
        "covered_days": covered,
        "failed_days": failed,
        "last_success_at": last_success.isoformat() if last_success else None,
    }


def annotation_payload(annotation, author, trip_driver=None):
    if annotation is None:
        return {
            "purpose": None,
            "description": None,
            "driver_id": None,
            "driver": None,
            "version": 1,
            "updated_at": None,
            "updated_by": None,
        }
    driver_info = None
    if trip_driver is not None:
        driver_info = {
            "id": str(trip_driver.id),
            "display_name": trip_driver.display_name,
            "historical_warning": HISTORICAL_ASSIGNMENT_WARNING,
        }
    return {
        "purpose": annotation.purpose,
        "description": annotation.description,
        "driver_id": str(annotation.driver_id) if annotation.driver_id else None,
        "driver": driver_info,
        "version": annotation.version,
        "updated_at": aware(annotation.updated_at).isoformat(),
        "updated_by": {"id": str(author.id), "display_name": author.display_name},
    }


def trip_summary(trip, annotation):
    start = aware(trip.start_at)
    end = aware(trip.end_at) if trip.end_at else None
    corrected = annotation.distance_km if annotation is not None else None
    distance = corrected if corrected is not None else trip.distance_km
    return {
        "id": str(trip.id),
        "vehicle_id": str(trip.vehicle_id),
        "start_at": start.isoformat(),
        "end_at": end.isoformat() if end else None,
        # SCRUM-71: local corrections are the effective values in every mileage view;
        # the raw WEBFLEET trip itself is never changed.
        "distance_km": float(distance) if distance is not None else None,
        "duration_seconds": int((end - start).total_seconds()) if end else None,
        "start_address": (annotation.start_label if annotation else None) or trip.start_address,
        "end_address": (annotation.end_label if annotation else None) or trip.end_address,
    }


def trip_payload(trip, annotation, author, trip_driver=None, vehicle_name=None):
    return {
        **trip_summary(trip, annotation),
        "vehicle_name": vehicle_name,
        "driver_id": str(trip.driver_id) if trip.driver_id else None,
        "withdrawn_at": aware(trip.withdrawn_at).isoformat() if trip.withdrawn_at else None,
        "annotation": annotation_payload(annotation, author, trip_driver),
        "geometry": None,
    }
