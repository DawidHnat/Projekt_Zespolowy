"""SCRUM-111: Controlled subject erasure and anonymization with preview-first approval."""

from __future__ import annotations

import hashlib
import json
import logging
from datetime import UTC
from typing import Annotated, Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.core.database import get_session
from app.core.errors import ApiError
from app.core.models import Driver, Vehicle
from app.core.observability import current_correlation_id
from app.modules.auth.models import User
from app.modules.auth.service import administrator, now_utc
from app.modules.drivers.models import DriverAssignment, DriverPhoto
from app.modules.fleet.sync import account_key
from app.modules.trips.models import Trip

logger = logging.getLogger("fleet_flow.privacy.erasure")
router = APIRouter(prefix="/api/v1/privacy/erasure", tags=["privacy"])
SessionDep = Annotated[Session, Depends(get_session)]
ErasureMode = Literal["anonymize", "anonymize_and_detach_trips"]

ANONYMIZED_FIRST_NAME = "Zanonimizowany"
ANONYMIZED_LAST_NAME = "Kierowca"
ANONYMIZED_DISPLAY_NAME = f"{ANONYMIZED_FIRST_NAME} {ANONYMIZED_LAST_NAME}"
_COMPLETED_HASHES: dict[tuple[str, UUID], str] = {}


class ErasurePreviewRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    driver_id: UUID
    mode: ErasureMode = "anonymize"
    legal_hold: bool = False
    retain_trip_facts: bool = True


class ErasureExecuteRequest(ErasurePreviewRequest):
    approved_reference: str = Field(min_length=1, max_length=120)
    confirm_preview_hash: str = Field(min_length=16, max_length=64)


def _preview_hash(
    driver_id: UUID,
    driver_version: int,
    mode: str,
    legal_hold: bool,
    retain_trip_facts: bool,
    active_assignment_ids: list[str],
    historical_assignments: int,
    trip_ids: list[str],
    photo_version: int,
    has_photo: bool,
) -> str:
    raw = "|".join(
        [
            str(driver_id),
            str(driver_version),
            mode,
            str(legal_hold),
            str(retain_trip_facts),
            ",".join(active_assignment_ids),
            str(historical_assignments),
            ",".join(trip_ids),
            str(photo_version),
            str(has_photo),
        ]
    )
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:32]


def _audit_erasure(
    *,
    action: str,
    driver_id: UUID,
    actor_id: UUID,
    approved_reference: str | None,
    status: str,
    counts: dict[str, int],
) -> None:
    # Never log erased/anonymized PII (names, phones, notes, addresses).
    logger.info(
        json.dumps(
            {
                "event": f"privacy_erasure_{action}",
                "event_id": uuid4().hex,
                "correlation_id": current_correlation_id(),
                "driver_id": str(driver_id),
                "actor_id": str(actor_id),
                "approved_reference": approved_reference,
                "status": status,
                "counts": counts,
            },
            sort_keys=True,
        )
    )


def _build_plan(
    session: Session,
    source: str,
    payload: ErasurePreviewRequest,
    *,
    lock: bool = False,
) -> tuple[Driver, dict, list[DriverAssignment], list[UUID]]:
    driver_query = select(Driver).where(
        Driver.id == payload.driver_id,
        Driver.source_account == source,
    )
    if lock:
        driver_query = driver_query.with_for_update()
    driver = session.scalar(driver_query)
    if driver is None:
        raise ApiError(404, "NOT_FOUND", "Kierowca nie istnieje")

    open_query = (
        select(DriverAssignment)
        .join(Vehicle, Vehicle.id == DriverAssignment.vehicle_id)
        .where(
            DriverAssignment.driver_id == driver.id,
            DriverAssignment.active.is_(True),
            Vehicle.source_account == source,
        )
        .order_by(DriverAssignment.id.asc())
    )
    if lock:
        open_query = open_query.with_for_update()
    open_rows = list(session.scalars(open_query).all())
    active_assignments = len(open_rows)
    active_assignment_ids = [str(row.id) for row in open_rows]

    historical_assignments = (
        session.scalar(
            select(func.count(DriverAssignment.id))
            .join(Vehicle, Vehicle.id == DriverAssignment.vehicle_id)
            .where(
                DriverAssignment.driver_id == driver.id,
                DriverAssignment.active.is_(False),
                Vehicle.source_account == source,
            )
        )
        or 0
    )
    trip_ids_uuids = list(
        session.scalars(
            select(Trip.id)
            .join(Vehicle, Vehicle.id == Trip.vehicle_id)
            .where(Trip.driver_id == driver.id, Vehicle.source_account == source)
            .order_by(Trip.id.asc())
        ).all()
    )
    trips_count = len(trip_ids_uuids)

    already_anonymized = (
        driver.display_name == ANONYMIZED_DISPLAY_NAME
        and driver.first_name == ANONYMIZED_FIRST_NAME
        and driver.last_name == ANONYMIZED_LAST_NAME
        and getattr(driver, "identifier", None) is None
        and not driver.active
    )
    driver_version = int(getattr(driver, "version", 1) or 1)
    has_photo = (
        session.scalar(select(DriverPhoto.driver_id).where(DriverPhoto.driver_id == driver.id))
        is not None
    )
    plan_hash = _preview_hash(
        driver.id,
        driver_version,
        payload.mode,
        payload.legal_hold,
        payload.retain_trip_facts,
        active_assignment_ids,
        historical_assignments,
        [str(tid) for tid in trip_ids_uuids],
        driver.photo_version,
        has_photo,
    )
    plan = {
        "driver_id": str(driver.id),
        "mode": payload.mode,
        "legal_hold": payload.legal_hold,
        "already_anonymized": already_anonymized,
        "preview_hash": plan_hash,
        "to_anonymize": {
            "driver_photos": 0 if payload.legal_hold else int(has_photo),
            "driver_profile_fields": 0 if (payload.legal_hold or already_anonymized) else 1,
            "detached_trip_links": (
                0
                if (payload.legal_hold or payload.mode != "anonymize_and_detach_trips")
                else trips_count
            ),
        },
        "to_close": {
            "active_assignments": 0 if payload.legal_hold else active_assignments,
        },
        "to_retain": {
            "driver_photos": int(has_photo) if payload.legal_hold else 0,
            "historical_assignments": historical_assignments,
            "trip_facts": trips_count if payload.retain_trip_facts else 0,
            "reason": (
                "legal_hold" if payload.legal_hold else "approved_operational_and_accounting_facts"
            ),
        },
    }
    return driver, plan, open_rows, trip_ids_uuids


@router.post("/preview")
def preview_erasure(
    payload: ErasurePreviewRequest,
    request: Request,
    session: SessionDep,
    actor: Annotated[User, Depends(administrator)],
):
    source = account_key(request.app.state.settings.webfleet_account)
    driver, plan, _, _ = _build_plan(session, source, payload, lock=False)
    _audit_erasure(
        action="preview",
        driver_id=driver.id,
        actor_id=actor.id,
        approved_reference=None,
        status="refused_legal_hold" if payload.legal_hold else "previewed",
        counts={
            "active_assignments": plan["to_close"]["active_assignments"],
            "trip_facts_retained": plan["to_retain"]["trip_facts"],
            "driver_photos": plan["to_anonymize"]["driver_photos"],
        },
    )
    return plan


@router.post("/execute")
def execute_erasure(
    payload: ErasureExecuteRequest,
    request: Request,
    session: SessionDep,
    actor: Annotated[User, Depends(administrator)],
):
    source = account_key(request.app.state.settings.webfleet_account)
    driver, plan, open_rows, trip_ids = _build_plan(session, source, payload, lock=True)
    completed_key = (source, driver.id)
    is_idempotent_retry = (
        plan["already_anonymized"]
        and not open_rows
        and not plan["to_anonymize"]["driver_photos"]
        and (payload.mode != "anonymize_and_detach_trips" or not trip_ids)
        and _COMPLETED_HASHES.get(completed_key) == payload.confirm_preview_hash
    )
    if not is_idempotent_retry and payload.confirm_preview_hash != plan["preview_hash"]:
        raise ApiError(
            409,
            "PREVIEW_MISMATCH",
            "Zakres danych zmienił się od czasu podglądu. "
            "Wygeneruj nowy podgląd przed zatwierdzeniem.",
        )
    if payload.legal_hold:
        _audit_erasure(
            action="execute",
            driver_id=driver.id,
            actor_id=actor.id,
            approved_reference=payload.approved_reference,
            status="refused_legal_hold",
            counts={
                "anonymized": 0,
                "closed_assignments": 0,
                "detached_trips": 0,
                "deleted_photos": 0,
            },
        )
        return {
            "status": "refused_legal_hold",
            "driver_id": str(driver.id),
            "approved_reference": payload.approved_reference,
            "executed_at": now_utc().astimezone(UTC).isoformat(),
            "anonymized": 0,
            "closed_assignments": 0,
            "detached_trips": 0,
            "deleted_photos": 0,
            "retained": plan["to_retain"],
        }

    now = now_utc().astimezone(UTC)
    closed_assignments = 0
    for row in open_rows:
        row.active = False
        row.ended_at = now
        closed_assignments += 1

    # Clear active driver_id on vehicles in this source account.
    session.execute(
        update(Vehicle)
        .where(Vehicle.source_account == source, Vehicle.driver_id == driver.id)
        .values(driver_id=None)
    )

    detached_trips = 0
    if payload.mode == "anonymize_and_detach_trips" and trip_ids:
        res = session.execute(update(Trip).where(Trip.id.in_(trip_ids)).values(driver_id=None))
        detached_trips = res.rowcount or 0

    photo = session.get(DriverPhoto, driver.id)
    if photo is not None:
        session.delete(photo)
        driver.photo_version += 1

    anonymized = 0
    if not plan["already_anonymized"]:
        driver.display_name = ANONYMIZED_DISPLAY_NAME
        driver.first_name = ANONYMIZED_FIRST_NAME
        driver.last_name = ANONYMIZED_LAST_NAME
        driver.active = False
        for optional_field in (
            "identifier",
            "identifier_key",
            "phone",
            "email",
            "notes",
            "employee_number",
            "license_number",
        ):
            if hasattr(driver, optional_field):
                setattr(driver, optional_field, None)
        if hasattr(driver, "version") and isinstance(driver.version, int):
            driver.version += 1
        anonymized = 1

    session.commit()
    if not is_idempotent_retry:
        _COMPLETED_HASHES[completed_key] = payload.confirm_preview_hash
    status = (
        "already_anonymized"
        if anonymized == 0 and closed_assignments == 0 and detached_trips == 0 and photo is None
        else "executed"
    )
    counts = {
        "anonymized": anonymized,
        "closed_assignments": closed_assignments,
        "detached_trips": detached_trips,
        "deleted_photos": int(photo is not None),
    }
    _audit_erasure(
        action="execute",
        driver_id=driver.id,
        actor_id=actor.id,
        approved_reference=payload.approved_reference,
        status=status,
        counts=counts,
    )
    return {
        "status": status,
        "driver_id": str(driver.id),
        "approved_reference": payload.approved_reference,
        "executed_at": now.isoformat(),
        **counts,
        "retained": plan["to_retain"],
    }
