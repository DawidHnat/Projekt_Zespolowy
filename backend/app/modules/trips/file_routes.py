"""Read-only import receipts and available history; writes use the private operator tool."""

from typing import Annotated

from fastapi import APIRouter, Depends, Request
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.database import get_session
from app.core.models import Vehicle
from app.modules.auth.service import aware, current_user
from app.modules.fleet.sync import account_key
from app.modules.trips.models import Trip, TripFileEntry, TripFileImport
from app.modules.trips.service import WARSAW

router = APIRouter(prefix="/api/v1/trips/file-imports", tags=["trips"])


@router.get("", dependencies=[Depends(current_user)])
def imported_history(request: Request, session: Annotated[Session, Depends(get_session)]):
    source = account_key(request.app.state.settings.webfleet_account)
    imports = session.scalars(
        select(TripFileImport)
        .where(TripFileImport.source_account == source)
        .order_by(TripFileImport.created_at.desc(), TripFileImport.id)
        .limit(10)
    ).all()
    count = session.scalar(
        select(func.count())
        .select_from(TripFileEntry)
        .join(Trip)
        .join(Vehicle)
        .where(Vehicle.source_account == source, Trip.withdrawn_at.is_(None))
    )
    latest = session.execute(
        select(Trip, Vehicle)
        .join(TripFileEntry)
        .join(Vehicle)
        .where(Vehicle.source_account == source, Trip.withdrawn_at.is_(None))
        .order_by(Trip.start_at.desc(), Trip.id)
        .limit(1)
    ).first()
    suggested = None
    if latest:
        trip, vehicle = latest
        day = aware(trip.start_at).astimezone(WARSAW).date()
        suggested = {
            "vehicle_id": str(vehicle.id),
            "vehicle_name": vehicle.name,
            "from_day": day.replace(day=1).isoformat(),
            "through": day.isoformat(),
        }
    vehicles = session.execute(
        select(
            Vehicle.id,
            Vehicle.name,
            Vehicle.archived,
            func.count(Trip.id),
            func.min(Trip.start_at),
            func.max(Trip.start_at),
        )
        .join(Trip, Trip.vehicle_id == Vehicle.id)
        .join(TripFileEntry)
        .where(Vehicle.source_account == source, Trip.withdrawn_at.is_(None))
        .group_by(Vehicle.id, Vehicle.name, Vehicle.archived)
        .order_by(Vehicle.name, Vehicle.id)
    ).all()
    return {
        "total_trips": count or 0,
        "suggested": suggested,
        "vehicles": [
            {
                "id": str(v[0]),
                "name": v[1],
                "archived": v[2],
                "trips": v[3],
                "first_day": aware(v[4]).astimezone(WARSAW).date().isoformat(),
                "last_day": aware(v[5]).astimezone(WARSAW).date().isoformat(),
            }
            for v in vehicles
        ],
        "imports": [
            {
                "id": str(i.id),
                "year": i.report_year,
                "created_at": aware(i.created_at).isoformat(),
                "first_day": i.first_day.isoformat(),
                "last_day": i.last_day.isoformat(),
                "summary": i.summary,
            }
            for i in imports
        ],
    }
