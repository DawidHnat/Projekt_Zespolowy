from datetime import UTC, datetime, timedelta
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.database import get_session
from app.core.errors import ApiError
from app.core.models import Vehicle
from app.modules.auth.models import User
from app.modules.auth.service import administrator, aware, check_origin, current_user, editor
from app.modules.fleet.sync import account_key
from app.modules.fuel_cards import vault
from app.modules.fuel_cards.models import CardAssignment, CardAudit, FuelCard, FuelPurchase
from app.modules.fuel_cards.schemas import CardCreate, CardUpdate, PinWrite, Versioned
from app.modules.fuel_cards.service import (
    apply_fields,
    audit,
    card_payload,
    check_version,
    find_card,
    finish,
    list_cards,
    replay,
)

router = APIRouter(
    prefix="/api/v1/fuel-cards", tags=["fuel-cards"], dependencies=[Depends(current_user)]
)
SessionDep = Annotated[Session, Depends(get_session)]
UserDep = Annotated[User, Depends(current_user)]
EditorDep = Annotated[User, Depends(editor)]
AdminDep = Annotated[User, Depends(administrator)]
Page = Annotated[int, Query(ge=1, le=100000)]
Size = Annotated[int, Query(ge=1, le=100)]


def source(request):
    return account_key(request.app.state.settings.webfleet_account)


@router.get("/operators")
def operators(request: Request, session: SessionDep):
    values = session.scalars(
        select(FuelCard.operator)
        .where(FuelCard.source_account == source(request))
        .distinct()
        .order_by(FuelCard.operator)
    ).all()
    return {"items": values, "pin_enabled": bool(request.app.state.settings.fuel_pin_keys)}


@router.get("")
def listing(
    request: Request,
    session: SessionDep,
    user: UserDep,
    q: Annotated[str, Query(max_length=100)] = "",
    operator: Annotated[str | None, Query(max_length=80)] = None,
    status: Literal["active", "inactive", "blocked"] | None = None,
    kind: Literal["vehicle", "canister", "other"] | None = None,
    assigned: bool | None = None,
    archived: bool | None = False,
    expired: bool | None = None,
    sort: Literal["newest", "oldest", "expiry-asc", "expiry-desc", "custom"] = "newest",
    profile: Literal["desktop", "compact"] = "desktop",
    page: Page = 1,
    page_size: Size = 25,
    include_order: bool = False,
):
    return list_cards(
        session,
        source(request),
        user,
        q.strip(),
        operator,
        status,
        kind,
        assigned,
        archived,
        expired,
        sort,
        profile,
        page,
        page_size,
        include_order,
    )


@router.get("/{card_id}")
def detail(card_id: UUID, request: Request, session: SessionDep):
    card = find_card(session, source(request), card_id)
    return card_payload(card, session.get(Vehicle, card.vehicle_id) if card.vehicle_id else None)


@router.get("/{card_id}/purchases")
def purchases(
    card_id: UUID, request: Request, session: SessionDep, page: Page = 1, page_size: Size = 25
):
    card = find_card(session, source(request), card_id)
    query = select(FuelPurchase).where(
        FuelPurchase.card_id == card.id, FuelPurchase.source_account == source(request)
    )
    total = session.scalar(select(func.count()).select_from(query.subquery())) or 0
    rows = session.scalars(
        query.order_by(FuelPurchase.occurred_at.desc(), FuelPurchase.id)
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return {
        "total": total,
        "page": page,
        "page_size": page_size,
        "items": [
            {"id": str(row.id), "occurred_at": aware(row.occurred_at).isoformat(), **row.facts}
            for row in rows
        ],
    }


@router.post("", status_code=201)
def create(body: CardCreate, request: Request, session: SessionDep, user: EditorDep):
    now = datetime.now(UTC)
    candidates = vault.fingerprints(
        {"kind": "create", "user": str(user.id), "body": body.model_dump(mode="json")}
    )
    card = session.get(FuelCard, body.request_id)
    if card:
        if card.source_account != source(request):
            raise ApiError(
                409, "CARD_IDENTIFIER_TAKEN", "Nie można utworzyć karty z tym identyfikatorem"
            )
        previous = replay(session, card, body.request_id, candidates)
        if previous:
            return previous
        raise ApiError(409, "CARD_REQUEST_CONFLICT", "Nie można ponowić tego zapisu")
    card = FuelCard(id=body.request_id, source_account=source(request), version=1, created_at=now)
    fields = body.model_dump(exclude={"request_id"})
    # The card row must exist before assignment rows; apply fields after the initial flush.
    vehicle_id = fields["vehicle_id"]
    for key, value in fields.items():
        setattr(card, key, None if key == "vehicle_id" else value)
    card.identifier_key = card.identifier.casefold()
    card.operator_key = card.operator.casefold()
    card.search_text = ""
    card.updated_at = now
    session.add(card)
    try:
        session.flush()
        fields["vehicle_id"] = vehicle_id
        apply_fields(session, card, fields, user, now)
        audit(session, card, user, "created")
        return finish(session, card, body, candidates[0])
    except IntegrityError:
        session.rollback()
        card = session.get(FuelCard, body.request_id)
        if card and card.source_account == source(request):
            previous = replay(session, card, body.request_id, candidates)
            if previous:
                return previous
        raise ApiError(
            409, "CARD_IDENTIFIER_TAKEN", "Wewnętrzny identyfikator karty jest już używany"
        ) from None


@router.put("/{card_id}")
def update(card_id: UUID, body: CardUpdate, request: Request, session: SessionDep, user: EditorDep):
    card = find_card(session, source(request), card_id, True)
    candidates = vault.fingerprints(
        {"kind": "update", "user": str(user.id), "body": body.model_dump(mode="json")}
    )
    previous = replay(session, card, body.request_id, candidates)
    if previous:
        return previous
    check_version(card, body.version)
    if card.pin_ciphertext is not None and body.operator.casefold() != card.operator_key:
        raise ApiError(409, "CARD_PIN_OPERATOR_CONFLICT", "Usuń PIN przed zmianą operatora")
    was_archived = card.archived
    apply_fields(
        session, card, body.model_dump(exclude={"version", "request_id"}), user, datetime.now(UTC)
    )
    card.version += 1
    audit(
        session,
        card,
        user,
        "archived"
        if card.archived and not was_archived
        else "restored"
        if was_archived and not card.archived
        else "updated",
    )
    try:
        return finish(session, card, body, candidates[0])
    except IntegrityError:
        session.rollback()
        raise ApiError(
            409, "CARD_IDENTIFIER_TAKEN", "Wewnętrzny identyfikator karty jest już używany"
        ) from None


@router.get("/{card_id}/assignments")
def assignments(
    card_id: UUID, request: Request, session: SessionDep, page: Page = 1, page_size: Size = 25
):
    find_card(session, source(request), card_id)
    query = (
        select(CardAssignment, Vehicle.name, Vehicle.license_plate, User.display_name)
        .join(Vehicle, Vehicle.id == CardAssignment.vehicle_id)
        .join(User, User.id == CardAssignment.started_by)
        .where(CardAssignment.card_id == card_id)
    )
    total = session.scalar(select(func.count()).select_from(query.subquery()))
    rows = session.execute(
        query.order_by(CardAssignment.started_at.desc(), CardAssignment.id)
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    return {
        "items": [
            {
                "id": str(a.id),
                "vehicle_id": str(a.vehicle_id),
                "vehicle_name": name,
                "license_plate": plate,
                "started_at": aware(a.started_at).isoformat(),
                "ended_at": aware(a.ended_at).isoformat() if a.ended_at else None,
                "author": author,
            }
            for a, name, plate, author in rows
        ],
        "total": total,
        "page": page,
        "page_size": page_size,
    }


@router.get("/{card_id}/access-log")
def access_log(
    card_id: UUID,
    request: Request,
    session: SessionDep,
    user: AdminDep,
    page: Page = 1,
    page_size: Size = 25,
):
    find_card(session, source(request), card_id)
    query = (
        select(CardAudit, User.display_name)
        .join(User, User.id == CardAudit.actor_id)
        .where(CardAudit.card_id == card_id)
    )
    total = session.scalar(select(func.count()).select_from(query.subquery()))
    rows = session.execute(
        query.order_by(CardAudit.occurred_at.desc(), CardAudit.id)
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    return {
        "items": [
            {
                "action": row.action,
                "author": author,
                "occurred_at": aware(row.occurred_at).isoformat(),
            }
            for row, author in rows
        ],
        "total": total,
        "page": page,
        "page_size": page_size,
    }


@router.put("/{card_id}/pin", dependencies=[Depends(check_origin)])
def set_pin(card_id: UUID, body: PinWrite, request: Request, session: SessionDep, user: AdminDep):
    card = find_card(session, source(request), card_id, True)
    value = body.pin.get_secret_value()
    if (
        not value.isascii()
        or not value.isdigit()
        or (card.operator_key in ("mol", "orlen") and len(value) != 4)
    ):
        raise ApiError(422, "CARD_PIN_FORMAT", "Sprawdź format PIN operatora")
    data = body.model_dump(mode="json", exclude={"pin"})
    data["pin"] = value
    candidates = vault.fingerprints(
        {"kind": "pin", "user": str(user.id), "body": data}, vault.keys(request.app.state.settings)
    )
    previous = replay(session, card, body.request_id, candidates)
    if previous:
        return previous
    check_version(card, body.version)
    card.pin_ciphertext = vault.encrypt(request.app.state.settings, card, value)
    card.version += 1
    card.updated_at = datetime.now(UTC)
    audit(session, card, user, "pin_set")
    return finish(session, card, body, candidates[0])


@router.delete("/{card_id}/pin", dependencies=[Depends(check_origin)])
def clear_pin(
    card_id: UUID, body: Versioned, request: Request, session: SessionDep, user: AdminDep
):
    card = find_card(session, source(request), card_id, True)
    candidates = vault.fingerprints(
        {"kind": "clear-pin", "user": str(user.id), "body": body.model_dump(mode="json")}
    )
    previous = replay(session, card, body.request_id, candidates)
    if previous:
        return previous
    check_version(card, body.version)
    card.pin_ciphertext = None
    card.version += 1
    card.updated_at = datetime.now(UTC)
    audit(session, card, user, "pin_cleared")
    return finish(session, card, body, candidates[0])


@router.post("/{card_id}/pin/reveal", dependencies=[Depends(check_origin)])
def reveal_pin(card_id: UUID, request: Request, session: SessionDep, user: UserDep):
    card = find_card(session, source(request), card_id, True)
    if user.role != "admin":
        audit(session, card, user, "pin_denied")
        session.commit()
        raise ApiError(403, "FORBIDDEN", "Brak uprawnienia do PIN")
    session.scalar(select(User).where(User.id == user.id).with_for_update())
    count = session.scalar(
        select(func.count())
        .select_from(CardAudit)
        .where(
            CardAudit.actor_id == user.id,
            CardAudit.action == "pin_revealed",
            CardAudit.occurred_at >= datetime.now(UTC) - timedelta(minutes=1),
        )
    )
    if count >= 10:
        raise ApiError(429, "RATE_LIMITED", "Zbyt wiele ujawnień")
    if card.pin_ciphertext is None:
        raise ApiError(404, "CARD_PIN_MISSING", "PIN nie jest zapisany")
    value = vault.decrypt(request.app.state.settings, card)
    audit(session, card, user, "pin_revealed")
    session.commit()
    return {"pin": value}
