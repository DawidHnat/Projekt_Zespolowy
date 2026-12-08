"""SCRUM-86: Global bounded search across vehicles, drivers, and fuel cards."""

from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import inspect, or_, select, text
from sqlalchemy.orm import Session

from app.core.database import get_session
from app.core.models import Driver, Vehicle
from app.modules.auth.service import current_user
from app.modules.fleet.sync import account_key

router = APIRouter(prefix="/api/v1/search", tags=["search"])
SessionDep = Annotated[Session, Depends(get_session)]


def _escape_like(term: str) -> str:
    return term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _search_cards_if_available(
    session: Session, source: str, pattern: str, limit: int
) -> tuple[list[dict], bool]:
    # SCRUM-43 fuel cards table may not yet be present on all branches.
    # Never search or return PIN or full card numbers — only name/label and last4.
    bind = session.get_bind()
    if bind is None or not inspect(bind).has_table("fuel_cards"):
        return [], False
    columns = {col["name"] for col in inspect(bind).get_columns("fuel_cards")}
    if not {"id", "label", "last4", "source_account"}.issubset(columns):
        return [], False
    rows = session.execute(
        text(
            "SELECT id, label, last4 FROM fuel_cards "
            "WHERE source_account = :source "
            "AND (LOWER(label) LIKE :pattern ESCAPE '\\' OR last4 LIKE :pattern ESCAPE '\\') "
            "ORDER BY label ASC, id ASC LIMIT :limit"
        ),
        {"source": source, "pattern": pattern, "limit": limit},
    ).all()
    return (
        [{"id": str(row[0]), "label": row[1], "last4": row[2]} for row in rows],
        True,
    )


@router.get("", dependencies=[Depends(current_user)])
def global_search(
    request: Request,
    session: SessionDep,
    q: Annotated[str, Query(max_length=100)] = "",
    limit: Annotated[int, Query(ge=1, le=10)] = 5,
):
    cleaned = " ".join(q.strip().split())
    if not cleaned:
        return {"query": "", "vehicles": [], "drivers": [], "cards": [], "cards_available": False}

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

    cards, cards_available = _search_cards_if_available(session, source, pattern, limit)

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
        "cards_available": cards_available,
    }
