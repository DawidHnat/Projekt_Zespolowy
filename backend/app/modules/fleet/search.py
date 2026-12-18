"""SCRUM-86: Global bounded search across vehicles, drivers, and fuel cards."""

from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.core.database import get_session
from app.core.models import Driver, Vehicle
from app.modules.auth.service import current_user
from app.modules.fleet.sync import account_key
from app.modules.fuel_cards.models import FuelCard

router = APIRouter(prefix="/api/v1/search", tags=["search"])
SessionDep = Annotated[Session, Depends(get_session)]


def _escape_like(term: str) -> str:
    return term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _search_cards(session: Session, source: str, pattern: str, limit: int) -> list[dict]:
    # Only public display fields. The register's search_text also includes the identifier.
    rows = session.execute(
        select(FuelCard.id, FuelCard.name, FuelCard.operator, FuelCard.last_four)
        .where(
            FuelCard.source_account == source,
            FuelCard.archived.is_(False),
            or_(
                FuelCard.name.ilike(pattern, escape="\\"),
                FuelCard.last_four.like(pattern, escape="\\"),
            ),
        )
        .order_by(FuelCard.name, FuelCard.operator, FuelCard.id)
        .limit(limit)
    )
    return [
        {"id": str(row.id), "label": row.name, "operator": row.operator, "last4": row.last_four}
        for row in rows
    ]


@router.get("", dependencies=[Depends(current_user)])
def global_search(
    request: Request,
    session: SessionDep,
    q: Annotated[str, Query(max_length=100)] = "",
    limit: Annotated[int, Query(ge=1, le=10)] = 5,
):
    cleaned = " ".join(q.strip().split())
    if not cleaned:
        return {"query": "", "vehicles": [], "drivers": [], "cards": [], "cards_available": True}

    source = account_key(request.app.state.settings.webfleet_account)
    pattern = f"%{_escape_like(cleaned.casefold())}%"

    vehicles = session.scalars(
        select(Vehicle)
        .where(
            Vehicle.source_account == source,
            Vehicle.active.is_(True),
            or_(
                Vehicle.search_name.like(pattern, escape="\\"),
                Vehicle.license_plate.ilike(pattern, escape="\\"),
            ),
        )
        .order_by(Vehicle.search_name.asc(), Vehicle.id.asc())
        .limit(limit)
    ).all()

    drivers = session.scalars(
        select(Driver)
        .where(
            Driver.source_account == source,
            or_(
                Driver.first_name.ilike(pattern, escape="\\"),
                Driver.last_name.ilike(pattern, escape="\\"),
                Driver.display_name.ilike(pattern, escape="\\"),
            ),
        )
        .order_by(Driver.last_name.asc(), Driver.first_name.asc(), Driver.id.asc())
        .limit(limit)
    ).all()

    cards = _search_cards(session, source, pattern, limit)

    return {
        "query": cleaned,
        "vehicles": [
            {
                "id": str(v.id),
                "name": v.name,
                "license_plate": v.license_plate,
            }
            for v in vehicles
        ],
        "drivers": [
            {
                "id": str(d.id),
                "first_name": d.first_name,
                "last_name": d.last_name,
                "active": d.active,
            }
            for d in drivers
        ],
        "cards": cards,
        "cards_available": True,
    }
