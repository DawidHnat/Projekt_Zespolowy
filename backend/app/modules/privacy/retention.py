"""SCRUM-109: Approved, versioned data retention execution with dry-run and legal holds."""

from __future__ import annotations

import json
import logging
from datetime import UTC, datetime, timedelta
from typing import Annotated, Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.database import get_session
from app.core.models import Vehicle
from app.core.observability import current_correlation_id
from app.modules.auth.models import PasswordResetToken, User
from app.modules.auth.service import administrator, now_utc
from app.modules.fleet.sync import account_key
from app.modules.trips.models import Trip, TripAnnotation, TripStop

logger = logging.getLogger("fleet_flow.privacy.retention")
router = APIRouter(prefix="/api/v1/privacy/retention", tags=["privacy"])
SessionDep = Annotated[Session, Depends(get_session)]
RetentionCategory = Literal["trips", "trip_stops", "password_reset_tokens"]


class CategoryRetentionRule(BaseModel):
    model_config = ConfigDict(extra="forbid")
    # None means no approved policy decision yet -> zero automatic deletion.
    retention_days: int | None = Field(default=None, ge=1, le=3650)
    preserve_annotated_trips: bool = True


class RetentionPolicyConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")
    policy_version: str = Field(min_length=1, max_length=64)
    approved_reference: str = Field(min_length=1, max_length=120)
    categories: dict[RetentionCategory, CategoryRetentionRule] = Field(default_factory=dict)
    legal_hold_vehicle_ids: list[UUID] = Field(default_factory=list, max_length=500)


class RetentionRunRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    policy: RetentionPolicyConfig
    dry_run: bool = True
    batch_size: int = Field(default=100, ge=1, le=500)


def _audit_retention(
    *,
    policy_version: str,
    approved_reference: str,
    dry_run: bool,
    actor_id: UUID,
    counts: dict[str, dict[str, int | str | bool]],
) -> None:
    # Structured audit log without raw GPS, addresses, or PII.
    logger.info(
        json.dumps(
            {
                "event": "privacy_retention_run",
                "event_id": uuid4().hex,
                "correlation_id": current_correlation_id(),
                "policy_version": policy_version,
                "approved_reference": approved_reference,
                "dry_run": dry_run,
                "actor_id": str(actor_id),
                "categories": counts,
            },
            sort_keys=True,
        )
    )


def execute_retention(
    session: Session,
    *,
    source_account: str,
    policy: RetentionPolicyConfig,
    actor_id: UUID,
    dry_run: bool = True,
    batch_size: int = 100,
    now: datetime | None = None,
) -> dict:
    current = (now or now_utc()).astimezone(UTC)
    held_vehicles = set(policy.legal_hold_vehicle_ids)
    results: dict[str, dict[str, int | str | bool]] = {}

    for category in ("trips", "trip_stops", "password_reset_tokens"):
        rule = policy.categories.get(category)
        if rule is None or rule.retention_days is None:
            results[category] = {
                "status": "skipped_no_policy",
                "eligible": 0,
                "deleted": 0,
                "skipped_hold": 0,
                "has_more": False,
            }
            continue

        cutoff = current - timedelta(days=rule.retention_days)
        if category == "trips":
            candidates = session.scalars(
                select(Trip)
                .join(Vehicle, Vehicle.id == Trip.vehicle_id)
                .where(
                    Vehicle.source_account == source_account,
                    Trip.start_at < cutoff,
                )
                .order_by(Trip.start_at.asc(), Trip.id.asc())
                .limit(batch_size + 1)
            ).all()
            has_more = len(candidates) > batch_size
            batch = candidates[:batch_size]
            annotated_ids = (
                set(
                    session.scalars(
                        select(TripAnnotation.trip_id).where(
                            TripAnnotation.trip_id.in_([t.id for t in batch])
                        )
                    ).all()
                )
                if batch and rule.preserve_annotated_trips
                else set()
            )
            to_delete = []
            skipped_hold = 0
            for trip in batch:
                if trip.vehicle_id in held_vehicles or trip.id in annotated_ids:
                    skipped_hold += 1
                    continue
                to_delete.append(trip.id)
            deleted = 0
            if not dry_run and to_delete:
                session.execute(
                    delete(TripAnnotation).where(TripAnnotation.trip_id.in_(to_delete))
                )
                res = session.execute(delete(Trip).where(Trip.id.in_(to_delete)))
                deleted = res.rowcount or 0
                session.commit()
            results[category] = {
                "status": "dry_run" if dry_run else "executed",
                "eligible": len(to_delete),
                "deleted": deleted,
                "skipped_hold": skipped_hold,
                "has_more": has_more,
            }
        elif category == "trip_stops":
            candidates = session.scalars(
                select(TripStop)
                .join(Vehicle, Vehicle.id == TripStop.vehicle_id)
                .where(
                    Vehicle.source_account == source_account,
                    TripStop.start_at < cutoff,
                )
                .order_by(TripStop.start_at.asc())
                .limit(batch_size + 1)
            ).all()
            has_more = len(candidates) > batch_size
            batch = candidates[:batch_size]
            to_delete = []
            skipped_hold = 0
            for stop in batch:
                if stop.vehicle_id in held_vehicles:
                    skipped_hold += 1
                    continue
                to_delete.append(stop)
            deleted = 0
            if not dry_run and to_delete:
                for stop in to_delete:
                    session.delete(stop)
                session.commit()
                deleted = len(to_delete)
            results[category] = {
                "status": "dry_run" if dry_run else "executed",
                "eligible": len(to_delete),
                "deleted": deleted,
                "skipped_hold": skipped_hold,
                "has_more": has_more,
            }
        elif category == "password_reset_tokens":
            candidates = session.scalars(
                select(PasswordResetToken.id)
                .where(PasswordResetToken.expires_at < cutoff)
                .limit(batch_size + 1)
            ).all()
            has_more = len(candidates) > batch_size
            batch_ids = candidates[:batch_size]
            deleted = 0
            if not dry_run and batch_ids:
                res = session.execute(
                    delete(PasswordResetToken).where(PasswordResetToken.id.in_(batch_ids))
                )
                deleted = res.rowcount or 0
                session.commit()
            results[category] = {
                "status": "dry_run" if dry_run else "executed",
                "eligible": len(batch_ids),
                "deleted": deleted,
                "skipped_hold": 0,
                "has_more": has_more,
            }

    _audit_retention(
        policy_version=policy.policy_version,
        approved_reference=policy.approved_reference,
        dry_run=dry_run,
        actor_id=actor_id,
        counts=results,
    )
    return {
        "policy_version": policy.policy_version,
        "approved_reference": policy.approved_reference,
        "dry_run": dry_run,
        "executed_at": current.isoformat(),
        "categories": results,
    }


@router.post("/run")
def run_retention(
    payload: RetentionRunRequest,
    request: Request,
    session: SessionDep,
    user: Annotated[User, Depends(administrator)],
):
    source = account_key(request.app.state.settings.webfleet_account)
    return execute_retention(
        session,
        source_account=source,
        policy=payload.policy,
        actor_id=user.id,
        dry_run=payload.dry_run,
        batch_size=payload.batch_size,
    )
