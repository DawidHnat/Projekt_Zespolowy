"""SCRUM-110: Authorized subject data export with manifest, strict isolation, and safe audit."""

from __future__ import annotations

import json
import logging
from datetime import UTC, datetime, timedelta
from typing import Annotated, Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.core.database import get_session
from app.core.errors import ApiError
from app.core.models import Driver, Vehicle
from app.core.observability import current_correlation_id
from app.modules.auth.models import User
from app.modules.auth.service import administrator, aware, now_utc
from app.modules.drivers.models import DriverAssignment
from app.modules.fleet.service import timestamp
from app.modules.fleet.sync import account_key
from app.modules.trips.models import Trip, TripAnnotation

logger = logging.getLogger("fleet_flow.privacy.export")
router = APIRouter(prefix="/api/v1/privacy/export", tags=["privacy"])
SessionDep = Annotated[Session, Depends(get_session)]
SubjectType = Literal["driver", "user"]

MAX_PERIOD_DAYS = 366
MAX_TRIPS = 1000
MAX_ASSIGNMENTS = 500
EXPORT_EXPIRY_HOURS = 24


class SubjectExportRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    subject_type: SubjectType
    subject_id: UUID
    approved_reference: str = Field(min_length=1, max_length=120)
    from_at: datetime | None = None
    to_at: datetime | None = None
    max_trips: int = Field(default=200, ge=1, le=MAX_TRIPS)

    @model_validator(mode="after")
    def validate_period(self):
        cleaned_ref = self.approved_reference.strip()
        if not cleaned_ref or any(ord(ch) < 32 for ch in cleaned_ref):
            raise ValueError("approved_reference must be a non-empty single-line identifier")
        self.approved_reference = cleaned_ref
        if (self.from_at is None) != (self.to_at is None):
            raise ValueError("Provide both from_at and to_at or omit both")
        if self.from_at is not None and self.to_at is not None:
            if self.from_at.tzinfo is None or self.to_at.tzinfo is None:
                raise ValueError("Timestamps must include timezone")
            lower, upper = aware(self.from_at), aware(self.to_at)
            if upper <= lower or upper - lower > timedelta(days=MAX_PERIOD_DAYS):
                raise ValueError("Period must be positive and at most 366 days")
        return self


def _audit_export(
    *,
    export_id: str,
    approved_reference: str,
    subject_type: str,
    subject_id: UUID,
    actor_id: UUID,
    record_counts: dict[str, int],
) -> None:
    logger.info(
        json.dumps(
            {
                "event": "privacy_subject_export",
                "event_id": uuid4().hex,
                "correlation_id": current_correlation_id(),
                "export_id": export_id,
                "approved_reference": approved_reference,
                "subject_type": subject_type,
                "subject_id": str(subject_id),
                "actor_id": str(actor_id),
                "counts": record_counts,
            },
            sort_keys=True,
        )
    )


@router.post("")
def export_subject_data(
    payload: SubjectExportRequest,
    request: Request,
    session: SessionDep,
    actor: Annotated[User, Depends(administrator)],
):
    now = now_utc().astimezone(UTC)
    export_id = uuid4().hex
    source = account_key(request.app.state.settings.webfleet_account)
    data_gaps: list[str] = []

    if payload.subject_type == "user":
        user = session.get(User, payload.subject_id)
        if user is None:
            raise ApiError(404, "NOT_FOUND", "Osoba nie istnieje")
        # Never export password hashes, session tokens, or reset/activation tokens.
        subject_data = {
            "id": str(user.id),
            "username": user.username,
            "display_name": user.display_name,
            "email": user.email,
            "role": user.role,
            "status": user.status,
        }
        counts = {"account_records": 1}
        _audit_export(
            export_id=export_id,
            approved_reference=payload.approved_reference,
            subject_type="user",
            subject_id=user.id,
            actor_id=actor.id,
            record_counts=counts,
        )
        return {
            "manifest": {
                "export_id": export_id,
                "approved_reference": payload.approved_reference,
                "subject_type": "user",
                "subject_id": str(user.id),
                "generated_at": now.isoformat(),
                "expires_at": (now + timedelta(hours=EXPORT_EXPIRY_HOURS)).isoformat(),
                "period_from": timestamp(payload.from_at),
                "period_to": timestamp(payload.to_at),
                "truncated": False,
                "data_gaps": data_gaps,
            },
            "data": {"account": subject_data},
        }

    driver = session.scalar(
        select(Driver).where(
            Driver.id == payload.subject_id,
            Driver.source_account == source,
        )
    )
    if driver is None:
        raise ApiError(404, "NOT_FOUND", "Kierowca nie istnieje")

    assignment_filters = [
        DriverAssignment.driver_id == driver.id,
        Vehicle.source_account == source,
    ]
    if payload.from_at is not None and payload.to_at is not None:
        lower, upper = aware(payload.from_at), aware(payload.to_at)
        assignment_filters.append(
            or_(DriverAssignment.started_at.is_(None), DriverAssignment.started_at <= upper)
        )
        assignment_filters.append(
            or_(DriverAssignment.ended_at.is_(None), DriverAssignment.ended_at >= lower)
        )

    assignments_raw = session.execute(
        select(DriverAssignment, Vehicle.name, Vehicle.license_plate)
        .join(Vehicle, Vehicle.id == DriverAssignment.vehicle_id)
        .where(*assignment_filters)
        .order_by(DriverAssignment.started_at.desc(), DriverAssignment.id.asc())
        .limit(MAX_ASSIGNMENTS + 1)
    ).all()
    assignments_truncated = len(assignments_raw) > MAX_ASSIGNMENTS
    assignments = [
        {
            "id": str(a.id),
            "vehicle_id": str(a.vehicle_id),
            "vehicle_name": v_name,
            "license_plate": plate,
            "started_at": timestamp(a.started_at),
            "ended_at": timestamp(a.ended_at),
            "active": a.active,
        }
        for a, v_name, plate in assignments_raw[:MAX_ASSIGNMENTS]
    ]
    if assignments_truncated:
        data_gaps.append("assignments_limit_reached")

    trip_filters = [
        or_(Trip.driver_id == driver.id, TripAnnotation.driver_id == driver.id),
        Vehicle.source_account == source,
    ]
    if payload.from_at is not None and payload.to_at is not None:
        trip_filters.append(Trip.start_at >= aware(payload.from_at))
        trip_filters.append(Trip.start_at <= aware(payload.to_at))
    else:
        data_gaps.append("unbounded_period_limited_to_max_trips")

    trips_raw = session.execute(
        select(Trip, TripAnnotation, Vehicle.name)
        .join(Vehicle, Vehicle.id == Trip.vehicle_id)
        .outerjoin(TripAnnotation, TripAnnotation.trip_id == Trip.id)
        .where(*trip_filters)
        .order_by(Trip.start_at.desc(), Trip.id.asc())
        .limit(payload.max_trips + 1)
    ).all()
    trips_truncated = len(trips_raw) > payload.max_trips
    trips = []
    for t, ann, v_name in trips_raw[: payload.max_trips]:
        is_source_driver = t.driver_id == driver.id
        is_annotation_driver = ann is not None and ann.driver_id == driver.id
        annotation_for_subject = ann is not None and (
            is_annotation_driver or (ann.driver_id is None and is_source_driver)
        )
        if is_source_driver and is_annotation_driver:
            driver_role = "source_and_annotation"
        elif is_source_driver:
            driver_role = "source_driver"
        else:
            driver_role = "annotation_driver"
        trips.append(
            {
                "id": str(t.id),
                "vehicle_id": str(t.vehicle_id),
                "vehicle_name": v_name,
                "driver_role": driver_role,
                "start_at": timestamp(t.start_at),
                "end_at": timestamp(t.end_at),
                "distance_km": float(t.distance_km) if t.distance_km is not None else None,
                "start_address": t.start_address,
                "end_address": t.end_address,
                "purpose": ann.purpose if annotation_for_subject else None,
                "description": ann.description if annotation_for_subject else None,
            }
        )
    if trips_truncated:
        data_gaps.append("trips_limit_reached")

    counts = {"assignments": len(assignments), "trips": len(trips)}
    _audit_export(
        export_id=export_id,
        approved_reference=payload.approved_reference,
        subject_type="driver",
        subject_id=driver.id,
        actor_id=actor.id,
        record_counts=counts,
    )
    return {
        "manifest": {
            "export_id": export_id,
            "approved_reference": payload.approved_reference,
            "subject_type": "driver",
            "subject_id": str(driver.id),
            "generated_at": now.isoformat(),
            "expires_at": (now + timedelta(hours=EXPORT_EXPIRY_HOURS)).isoformat(),
            "period_from": timestamp(payload.from_at),
            "period_to": timestamp(payload.to_at),
            "truncated": assignments_truncated or trips_truncated,
            "data_gaps": data_gaps,
        },
        "data": {
            "driver": {
                "id": str(driver.id),
                "first_name": driver.first_name,
                "last_name": driver.last_name,
                "active": driver.active,
            },
            "assignments": assignments,
            "trips": trips,
        },
    }
