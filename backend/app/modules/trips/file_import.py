"""Preview and atomic operator commit; never mutate annotations or the vehicle card."""

from __future__ import annotations

import json
import re
from collections import Counter, defaultdict
from datetime import UTC, datetime
from hashlib import sha256
from uuid import NAMESPACE_URL, uuid4, uuid5

from sqlalchemy import func, select, text

from app.core.models import Vehicle
from app.modules.audit.service import record_audit_event
from app.modules.auth.models import User
from app.modules.auth.service import aware
from app.modules.drivers.models import DriverAssignment
from app.modules.fleet.sync import source_lock_id
from app.modules.trips.file_parser import ParsedReport, ReportError
from app.modules.trips.models import Trip, TripFileEntry, TripFileImport
from app.modules.trips.overlap import IntervalIndex
from app.modules.trips.service import WARSAW


def fingerprint(value):
    return sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def normalized(value):
    return re.sub(r"[^\w]", "", value or "").casefold()


def vehicle_candidates(label, vehicles):
    key = normalized(label)
    exact = [
        v
        for v in vehicles
        if key in {normalized(v.name), normalized(v.license_plate), normalized(v.number)} - {""}
    ]
    if exact:
        return exact
    # Match the entire registration token, not just its trailing digits.
    return [
        v
        for v in vehicles
        if len(normalized(v.license_plate)) >= 5
        and any(c.isdigit() for c in v.license_plate or "")
        and re.search(
            r"(?<!\w)" + r"[\s-]*".join(map(re.escape, normalized(v.license_plate))) + r"(?!\w)",
            label.casefold(),
        )
    ]


def row_facts(row):
    return {
        "start": row.start.isoformat(),
        "end": row.end.isoformat(),
        "distance": str(row.distance) if row.distance is not None else None,
        "start_address": row.start_address,
        "end_address": row.end_address,
        "source": row.source_values,
    }


def natural_key(vehicle_id, start, end):
    return fingerprint([str(vehicle_id), aware(start).isoformat(), aware(end).isoformat()])


def _same_facts(trip, row):
    return (
        trip.distance_km == row.distance
        and (trip.start_address or "").strip() == (row.start_address or "").strip()
        and (trip.end_address or "").strip() == (row.end_address or "").strip()
        and trip.withdrawn_at is None
    )


def preview(
    session,
    source: str,
    report: ParsedReport,
    *,
    mapping=None,
    keep_existing=False,
    historical_labels=(),
):
    mapping = mapping or {}
    vehicles = session.scalars(select(Vehicle).where(Vehicle.source_account == source)).all()
    by_id = {str(v.id): v for v in vehicles}
    labels = sorted({row.label for row in report.rows})
    historical_labels = set(historical_labels)
    if (set(mapping) | historical_labels) - set(labels):
        raise ReportError("UNKNOWN_MAPPING_LABEL")
    matches, unresolved, groups = {}, [], []
    for label in labels:
        candidates = vehicle_candidates(label, vehicles)
        if label in mapping:
            chosen = by_id.get(str(mapping[label]))
            if chosen is None:
                raise ReportError("MAPPING_OUTSIDE_SOURCE")
        else:
            chosen = candidates[0] if len(candidates) == 1 else None
        historical_new = False
        if chosen is None and not candidates and label in historical_labels:
            if len(label) > 200:
                raise ReportError("HISTORICAL_NAME_TOO_LONG")
            chosen = Vehicle(
                id=uuid5(NAMESPACE_URL, "fleet-flow:historical-xlsx:" + source + ":" + label),
                source_account=source,
                external_uid=None,
                is_manual=True,
                name=label,
                active=False,
                archived=True,
                card_version=1,
                archived_reason="Pojazd historyczny z raportu XLSX — bez bieżącej telemetrii",
            )
            chosen._file_import_new = True
            historical_new = True
        groups.append(
            {
                "label": label,
                "vehicle_id": str(chosen.id) if chosen else None,
                "candidates": [{"id": str(v.id), "name": v.name} for v in candidates],
                "create_historical": historical_new,
            }
        )
        if chosen:
            matches[label] = chosen
        else:
            unresolved.append(label)
    existing = defaultdict(list)
    existing_intervals, input_intervals = defaultdict(list), defaultdict(list)
    ids = {v.id for v in matches.values()}
    if ids and report.rows:
        low, high = min(r.start for r in report.rows), max(r.end for r in report.rows)
        for trip in session.scalars(
            select(Trip).where(
                Trip.vehicle_id.in_(ids),
                Trip.start_at <= high,
                func.coalesce(Trip.end_at, Trip.start_at) >= low,
            )
        ):
            existing[
                natural_key(trip.vehicle_id, trip.start_at, trip.end_at or trip.start_at)
            ].append(trip)
            existing_intervals[trip.vehicle_id].append(
                (
                    trip.start_at,
                    trip.end_at,
                    natural_key(trip.vehicle_id, trip.start_at, trip.end_at or trip.start_at),
                )
            )
    for row in report.rows:
        if vehicle := matches.get(row.label):
            input_intervals[vehicle.id].append(
                (row.start, row.end, natural_key(vehicle.id, row.start, row.end))
            )
    existing_intervals = {vid: IntervalIndex(rows) for vid, rows in existing_intervals.items()}
    input_intervals = {vid: IntervalIndex(rows) for vid, rows in input_intervals.items()}
    entries = (
        {
            item.trip_id: item
            for item in session.scalars(
                select(TripFileEntry).join(Trip).where(Trip.vehicle_id.in_(ids))
            )
        }
        if ids
        else {}
    )
    actions, seen, conflicts = [], {}, []
    for row in report.rows:
        vehicle = matches.get(row.label)
        if not vehicle:
            continue
        key = natural_key(vehicle.id, row.start, row.end)
        facts_hash = fingerprint(row_facts(row))
        if key in seen:
            if seen[key] != facts_hash:
                conflicts.append({"file": row.file, "row": row.row, "code": "OVERLAP_CONFLICT"})
            continue
        seen[key] = facts_hash
        indexes = (existing_intervals.get(vehicle.id), input_intervals.get(vehicle.id))
        if any(
            index and index.has_overlap(row.start, row.end, excluding_key=key) for index in indexes
        ):
            conflicts.append({"file": row.file, "row": row.row, "code": "AMBIGUOUS_TRIP_OVERLAP"})
            continue
        candidates = existing.get(key, [])
        trip = candidates[0] if len(candidates) == 1 else None
        conflict = len(candidates) > 1
        if trip:
            entry = entries.get(trip.id)
            conflict = (entry.source_hash != facts_hash) if entry else not _same_facts(trip, row)
            # A previously withdrawn API record must never be silently resurrected.
            conflict = conflict or trip.withdrawn_at is not None
        if conflict:
            if len(candidates) != 1 or not keep_existing:
                conflicts.append(
                    {"file": row.file, "row": row.row, "code": "EXISTING_TRIP_CONFLICT"}
                )
                continue
        actions.append((row, vehicle, trip, key, facts_hash, bool(conflict)))
    issue_counts = Counter(code for row in report.rows for code in row.issues)
    summary = {
        "year": 2026,
        "files": report.file_count,
        "input_rows": report.input_rows,
        "outside_year": report.outside_year,
        "parsed_rows": len(report.rows),
        "invalid_rows": len(report.errors),
        "unmatched_labels": len(unresolved),
        "conflicts": len(conflicts),
        "new_trips": sum(t is None for _, _, t, _, _, _ in actions),
        "existing_trips": sum(t is not None for _, _, t, _, _, _ in actions),
        "kept_existing": sum(keep for _, _, _, _, _, keep in actions),
        "duplicate_rows": len(report.rows)
        - len(seen)
        - sum(r.label in unresolved for r in report.rows),
        "issues": dict(issue_counts),
        "vehicles": len(ids),
        "new_historical_vehicles": sum(g["create_historical"] for g in groups),
    }
    signature = fingerprint(
        {
            "content": report.digest,
            "source": source,
            "keep_existing": keep_existing,
            "errors": report.errors,
            "groups": groups,
            "summary": summary,
            "actions": [
                [
                    key,
                    facts,
                    str(t.id) if t else None,
                    t.withdrawn_at.isoformat() if t and t.withdrawn_at else None,
                    str(v.id),
                    v.card_version,
                ]
                for _, v, t, key, facts, _ in actions
            ],
        }
    )
    return {
        "summary": summary,
        "plan_sha256": signature,
        "vehicles": groups,
        "errors": [*report.errors, *conflicts],
        "unmatched": unresolved,
        "_actions": actions,
    }


def commit(
    session,
    source,
    report,
    *,
    actor: User,
    expected_plan: str,
    mapping=None,
    keep_existing=False,
    historical_labels=(),
):
    if actor.role not in {"editor", "admin"} or not actor.active:
        raise ReportError("EDITOR_REQUIRED")
    if session.bind.dialect.name == "postgresql":
        lock = source_lock_id(sha256(("trip-history:" + source).encode()).hexdigest())
        if not session.scalar(text("SELECT pg_try_advisory_xact_lock(:key)"), {"key": lock}):
            raise ReportError("IMPORT_BUSY")
    actor = session.scalar(
        select(User)
        .where(User.id == actor.id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if actor is None or actor.role not in {"editor", "admin"} or not actor.active:
        raise ReportError("EDITOR_REQUIRED")
    previous = session.scalar(
        select(TripFileImport).where(
            TripFileImport.source_account == source, TripFileImport.content_hash == report.digest
        )
    )
    if previous:
        return {"import_id": str(previous.id), "already_imported": True, **previous.summary}
    plan = preview(
        session,
        source,
        report,
        mapping=mapping,
        keep_existing=keep_existing,
        historical_labels=historical_labels,
    )
    if expected_plan != plan["plan_sha256"]:
        raise ReportError("PREVIEW_CHANGED")
    if plan["errors"] or plan["unmatched"] or not plan["_actions"]:
        raise ReportError("UNRESOLVED_IMPORT")
    now = datetime.now(UTC)
    new_vehicles = {
        v.id: v for _, v, *_ in plan["_actions"] if getattr(v, "_file_import_new", False)
    }
    for vehicle in new_vehicles.values():
        vehicle.archived_at = now
        vehicle.archived_by = actor.id
    session.add_all(new_vehicles.values())
    session.flush()
    for vehicle in new_vehicles.values():
        record_audit_event(
            session,
            entity_type="vehicle",
            entity_id=vehicle.id,
            vehicle_id=vehicle.id,
            actor_id=actor.id,
            source_account=source,
            operation="vehicle.historical_file_created",
            changes={
                "origin": {"before": None, "after": "manual"},
                "archived": {"before": None, "after": True},
            },
        )
    batch = TripFileImport(
        id=uuid4(),
        source_account=source,
        content_hash=report.digest,
        report_year=2026,
        created_by=actor.id,
        created_at=now,
        first_day=min(r.start.astimezone(WARSAW).date() for r, *_ in plan["_actions"]),
        last_day=max(r.start.astimezone(WARSAW).date() for r, *_ in plan["_actions"]),
        summary=plan["summary"],
    )
    session.add(batch)
    session.flush()
    vehicle_ids = {v.id for _, v, *_ in plan["_actions"]}
    assignments = session.scalars(
        select(DriverAssignment).where(DriverAssignment.vehicle_id.in_(vehicle_ids))
    ).all()
    existing_ids = {t.id for _, _, t, *_ in plan["_actions"] if t is not None}
    old_entries = (
        set(
            session.scalars(
                select(TripFileEntry.trip_id).where(TripFileEntry.trip_id.in_(existing_ids))
            )
        )
        if existing_ids
        else set()
    )
    new_trips, provenance = [], []
    for row, vehicle, trip, key, facts_hash, kept in plan["_actions"]:
        if trip is None:
            historical = {
                a.driver_id
                for a in assignments
                if a.vehicle_id == vehicle.id
                and aware(a.started_at) <= row.start
                and (a.ended_at is None or aware(a.ended_at) > row.start)
            }
            trip = Trip(
                id=uuid4(),
                vehicle_id=vehicle.id,
                external_uid="xlsx:" + key,
                start_at=row.start,
                end_at=row.end,
                distance_km=row.distance,
                start_address=row.start_address,
                end_address=row.end_address,
                driver_id=next(iter(historical)) if len(historical) == 1 else None,
            )
            new_trips.append(trip)
        if trip.id not in old_entries:
            provenance.append(
                TripFileEntry(
                    trip_id=trip.id,
                    import_id=batch.id,
                    natural_key=key,
                    source_hash=facts_hash,
                    source_values=row.source_values,
                    issues=[*row.issues, *(["EXISTING_API_VALUES_KEPT"] if kept else [])],
                )
            )
            old_entries.add(trip.id)
    session.add_all(new_trips)
    session.flush()
    session.add_all(provenance)
    session.flush()
    # The caller owns commit/rollback for the whole batch, including this receipt.
    return {"import_id": str(batch.id), "already_imported": False, **batch.summary}
