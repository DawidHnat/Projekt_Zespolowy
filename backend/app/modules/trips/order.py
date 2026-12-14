"""SCRUM-72: persistent ledger order per vehicle and month, and continuity warnings.

The order stores stable trip ids only. A trip missing from the stored list (new import,
manual entry, moved in from another month) is placed chronologically, after the last
entry that started no later than it. Excluded entries keep their place but are skipped
when neighbours are compared. Warning rules are provisional until the PO decides on
address normalisation and point tolerance: a time conflict, or a start place that
differs from the previous end place after normalisation. Missing data is "unknown",
never a warning and never a false "ok".
"""

import re
import unicodedata
from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from sqlalchemy import and_, case, func, select
from sqlalchemy.orm import Session

from app.core.models import Vehicle
from app.modules.auth.service import aware
from app.modules.trips.models import Trip, TripAnnotation, TripLedgerOrder
from app.modules.trips.service import WARSAW


def effective_columns():
    """Distance and places of an entry: a WEBFLEET correction wins over the raw value."""

    def corrected(local, raw):
        return case(
            (and_(Trip.origin == "webfleet", local.is_not(None)), local),
            else_=raw,
        )

    return (
        corrected(TripAnnotation.distance_km, Trip.distance_km),
        corrected(TripAnnotation.start_label, Trip.start_address),
        corrected(TripAnnotation.end_label, Trip.end_address),
    )


@dataclass(frozen=True)
class OrderRow:
    id: UUID
    vehicle_id: UUID
    start_at: datetime
    start_known: bool
    end_at: datetime | None
    start_label: str | None
    end_label: str | None
    excluded: bool


def month_rows(
    session: Session, source: str, lower, upper, vehicle_ids=None
) -> dict[UUID, list[OrderRow]]:
    """Every current entry of the month per vehicle, chronologically (filters ignored)."""
    _, start_label, end_label = effective_columns()
    statement = (
        select(
            Trip.id,
            Trip.vehicle_id,
            Trip.start_at,
            Trip.end_at,
            Trip.start_time_known,
            start_label,
            end_label,
            TripAnnotation.excluded_at,
        )
        .select_from(Trip)
        .join(Vehicle, Vehicle.id == Trip.vehicle_id)
        .outerjoin(TripAnnotation, TripAnnotation.trip_id == Trip.id)
        .where(
            Vehicle.source_account == source,
            Trip.start_at >= lower,
            Trip.start_at < upper,
            Trip.withdrawn_at.is_(None),
        )
        .order_by(Trip.vehicle_id, Trip.start_at, Trip.id)
    )
    if vehicle_ids is not None:
        statement = statement.where(Trip.vehicle_id.in_(list(vehicle_ids)))
    grouped: dict[UUID, list[OrderRow]] = {}
    for row in session.execute(statement):
        grouped.setdefault(row[1], []).append(
            OrderRow(
                id=row[0],
                vehicle_id=row[1],
                start_at=aware(row[2]),
                end_at=aware(row[3]) if row[3] else None,
                start_known=bool(row[4]),
                start_label=row[5],
                end_label=row[6],
                excluded=row[7] is not None,
            )
        )
    return grouped


def apply_order(chronological: list[OrderRow], stored: list[str] | None) -> list[OrderRow]:
    """Saved order plus the missing rows, each after the last row that started no later.

    O(n log n): rows are added in time order, and the last qualifying position never moves
    backwards (the set of rows that started no later only grows, and an inserted row
    qualifies for every later one), so one sweep over the saved rows sorted by start
    places every missing row into a bucket after a saved row.
    """
    if not stored:
        return list(chronological)
    by_id = {str(row.id): row for row in chronological}
    saved: list[OrderRow] = []
    for ident in stored:
        row = by_id.pop(str(ident), None)
        if row is not None:
            saved.append(row)
    if not by_id:
        return saved
    by_start = sorted(range(len(saved)), key=lambda index: saved[index].start_at)
    buckets: dict[int, list[OrderRow]] = {}
    cursor, last = 0, -1
    for row in chronological:
        if str(row.id) not in by_id:
            continue
        while cursor < len(by_start) and saved[by_start[cursor]].start_at <= row.start_at:
            last = max(last, by_start[cursor])
            cursor += 1
        buckets.setdefault(last, []).append(row)
    result = list(buckets.get(-1, []))
    for index, row in enumerate(saved):
        result.append(row)
        result.extend(buckets.get(index, []))
    return result


def stored_orders(session: Session, month: str, vehicle_ids, *, lock=False):
    statement = select(TripLedgerOrder).where(
        TripLedgerOrder.month == month, TripLedgerOrder.vehicle_id.in_(list(vehicle_ids))
    )
    if lock:
        statement = statement.with_for_update().execution_options(populate_existing=True)
    return {order.vehicle_id: order for order in session.scalars(statement)}


def ordered_month(
    session: Session, source: str, month: str, lower, upper, vehicle_ids=None, orders=None
) -> dict[UUID, list[OrderRow]]:
    """Effective order; `orders` is a snapshot the caller also takes the version from."""
    rows = month_rows(session, source, lower, upper, vehicle_ids)
    if orders is None:
        orders = stored_orders(session, month, rows.keys()) if rows else {}
    return {
        vehicle: apply_order(items, orders[vehicle].trip_ids if vehicle in orders else None)
        for vehicle, items in rows.items()
    }


def normalize_place(value: str | None) -> str:
    """Case, accents of spacing and punctuation do not make two places different."""
    text = unicodedata.normalize("NFKC", value or "").casefold()
    text = re.sub(r"[^\w]+", " ", text)
    return " ".join(text.split())


_clock = "%d.%m %H:%M"


def _local(instant: datetime) -> str:
    return instant.astimezone(WARSAW).strftime(_clock)


def continuity(previous: OrderRow | None, row: OrderRow) -> dict:
    """How an entry follows the previous active entry of the same vehicle."""
    if previous is None:
        return {"state": "first", "previous_id": None, "warnings": [], "unknown": []}
    warnings: list[str] = []
    unknown: list[str] = []
    if not row.start_known or not previous.start_known:
        # A placeholder 00:00 of an entry without its start time is not compared.
        unknown.append("Brak godziny rozpoczęcia tej lub poprzedniej trasy.")
    elif row.start_at < previous.start_at:
        warnings.append(
            f"Kolejność niezgodna z czasem: poprzednia trasa zaczęła się później "
            f"({_local(previous.start_at)})."
        )
    elif previous.end_at is None:
        unknown.append("Brak godziny zakończenia poprzedniej trasy.")
    elif row.start_at < previous.end_at:
        warnings.append(f"Trasa zaczyna się przed końcem poprzedniej ({_local(previous.end_at)}).")
    end, start = normalize_place(previous.end_label), normalize_place(row.start_label)
    if not end or not start:
        unknown.append("Brak miejsca końca poprzedniej trasy lub początku tej trasy.")
    elif end != start:
        warnings.append(
            f"Początek „{row.start_label}” różni się od końca poprzedniej trasy "
            f"„{previous.end_label}”."
        )
    state = "warning" if warnings else "unknown" if unknown else "ok"
    return {
        "state": state,
        "previous_id": str(previous.id),
        "warnings": warnings,
        "unknown": unknown,
    }


def continuity_map(ordered: list[OrderRow], before: OrderRow | None = None) -> dict[UUID, dict]:
    """Continuity of every active entry against the previous active one (excluded skipped)."""
    result: dict[UUID, dict] = {}
    previous = before
    for row in ordered:
        if row.excluded:
            continue
        result[row.id] = continuity(previous, row)
        previous = row
    return result


def last_before(session: Session, source: str, lower, vehicle_ids) -> dict[UUID, OrderRow]:
    """Latest active entry of each vehicle that started before `lower` (any earlier month)."""
    _, start_label, end_label = effective_columns()
    latest = (
        select(Trip.vehicle_id, func.max(Trip.start_at).label("start_at"))
        .join(Vehicle, Vehicle.id == Trip.vehicle_id)
        .outerjoin(TripAnnotation, TripAnnotation.trip_id == Trip.id)
        .where(
            Vehicle.source_account == source,
            Trip.vehicle_id.in_(list(vehicle_ids)),
            Trip.start_at < lower,
            Trip.withdrawn_at.is_(None),
            TripAnnotation.excluded_at.is_(None),
        )
        .group_by(Trip.vehicle_id)
        .subquery()
    )
    rows = session.execute(
        select(
            Trip.id,
            Trip.vehicle_id,
            Trip.start_at,
            Trip.end_at,
            Trip.start_time_known,
            start_label,
            end_label,
        )
        .join(
            latest, (latest.c.vehicle_id == Trip.vehicle_id) & (latest.c.start_at == Trip.start_at)
        )
        .outerjoin(TripAnnotation, TripAnnotation.trip_id == Trip.id)
        .where(Trip.withdrawn_at.is_(None), TripAnnotation.excluded_at.is_(None))
        .order_by(Trip.vehicle_id, Trip.id)
    )
    found: dict[UUID, OrderRow] = {}
    for row in rows:
        found.setdefault(
            row[1],
            OrderRow(
                id=row[0],
                vehicle_id=row[1],
                start_at=aware(row[2]),
                end_at=aware(row[3]) if row[3] else None,
                start_known=bool(row[4]),
                start_label=row[5],
                end_label=row[6],
                excluded=False,
            ),
        )
    return found


def last_active(ordered: list[OrderRow]) -> OrderRow | None:
    return next((row for row in reversed(ordered) if not row.excluded), None)
