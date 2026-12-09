"""SCRUM-109: Approved, versioned data retention execution with dry-run and legal holds."""

from __future__ import annotations

import json
import logging
from datetime import UTC, datetime, timedelta
from typing import Annotated, Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import delete, exists, func, select
from sqlalchemy.orm import Session

from app.core.database import get_session
from app.core.models import Vehicle
from app.core.observability import current_correlation_id
from app.modules.auth.models import PasswordReset, User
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
            base_filters = [
                Vehicle.source_account == source_account,
                Trip.start_at < cutoff,
            ]
            annotated_exists = exists(select(1).where(TripAnnotation.trip_id == Trip.id))
            eligible_filters = list(base_filters)
            if held_vehicles:
                eligible_filters.append(Trip.vehicle_id.notin_(held_vehicles))
            if rule.preserve_annotated_trips:
                eligible_filters.append(~annotated_exists)

            total_old = int(
                session.scalar(
                    select(func.count())
                    .select_from(Trip)
                    .join(Vehicle, Vehicle.id == Trip.vehicle_id)
                    .where(*base_filters)
                )
                or 0
            )
            total_eligible = int(
                session.scalar(
                    select(func.count())
                    .select_from(Trip)
                    .join(Vehicle, Vehicle.id == Trip.vehicle_id)
                    .where(*eligible_filters)
                )
                or 0
            )
            skipped_hold = max(0, total_old - total_eligible)

            eligible_query = (
                select(Trip.id)
                .join(Vehicle, Vehicle.id == Trip.vehicle_id)
                .where(*eligible_filters)
                .order_by(Trip.start_at.asc(), Trip.id.asc())
                .limit(batch_size + 1)
            )
            if not dry_run:
                eligible_query = eligible_query.with_for_update()
            candidates = list(session.scalars(eligible_query).all())
            has_more = len(candidates) > batch_size
            to_delete = candidates[:batch_size]
            deleted = 0
            if not dry_run and to_delete:
                if rule.preserve_annotated_trips:
                    # Re-check annotation absence inside the same transaction so a concurrent
                    # annotation save is never deleted.
                    res = session.execute(
                        delete(Trip).where(
                            Trip.id.in_(to_delete),
                            ~annotated_exists,
                        )
                    )
                else:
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
            if not dry_run and deleted:
                _audit_retention(
                    policy_version=policy.policy_version,
                    approved_reference=policy.approved_reference,
                    dry_run=False,
                    actor_id=actor_id,
                    counts={category: results[category]},
                )
        elif category == "trip_stops":
            base_filters = [
                Vehicle.source_account == source_account,
                TripStop.start_at < cutoff,
            ]
            eligible_filters = list(base_filters)
            if held_vehicles:
                eligible_filters.append(TripStop.vehicle_id.notin_(held_vehicles))

            total_old = int(
                session.scalar(
                    select(func.count())
                    .select_from(TripStop)
                    .join(Vehicle, Vehicle.id == TripStop.vehicle_id)
                    .where(*base_filters)
                )
                or 0
            )
            total_eligible = int(
                session.scalar(
                    select(func.count())
                    .select_from(TripStop)
                    .join(Vehicle, Vehicle.id == TripStop.vehicle_id)
                    .where(*eligible_filters)
                )
                or 0
            )
            skipped_hold = max(0, total_old - total_eligible)

            candidates = session.scalars(
                select(TripStop)
                .join(Vehicle, Vehicle.id == TripStop.vehicle_id)
                .where(*eligible_filters)
                .order_by(TripStop.start_at.asc())
                .limit(batch_size + 1)
            ).all()
            has_more = len(candidates) > batch_size
            to_delete = list(candidates[:batch_size])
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
            if not dry_run and deleted:
                _audit_retention(
                    policy_version=policy.policy_version,
                    approved_reference=policy.approved_reference,
                    dry_run=False,
                    actor_id=actor_id,
                    counts={category: results[category]},
                )
        elif category == "password_reset_tokens":
            candidates = list(
                session.scalars(
                    select(PasswordReset.token_hash)
                    .where(PasswordReset.expires_at < cutoff)
                    .order_by(PasswordReset.expires_at.asc(), PasswordReset.token_hash.asc())
                    .limit(batch_size + 1)
                ).all()
            )
            has_more = len(candidates) > batch_size
            batch_hashes = candidates[:batch_size]
            deleted = 0
            if not dry_run and batch_hashes:
                res = session.execute(
                    delete(PasswordReset).where(PasswordReset.token_hash.in_(batch_hashes))
                )
                deleted = res.rowcount or 0
                session.commit()
            results[category] = {
                "status": "dry_run" if dry_run else "executed",
                "eligible": len(batch_hashes),
                "deleted": deleted,
                "skipped_hold": 0,
                "has_more": has_more,
            }
            if not dry_run and deleted:
                _audit_retention(
                    policy_version=policy.policy_version,
                    approved_reference=policy.approved_reference,
                    dry_run=False,
                    actor_id=actor_id,
                    counts={category: results[category]},
                )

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
