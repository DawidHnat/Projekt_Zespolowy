from datetime import UTC, datetime
from zoneinfo import ZoneInfo

from sqlalchemy import case, func, or_, select

from app.core.errors import ApiError
from app.core.models import Vehicle
from app.modules.auth.service import aware
from app.modules.fuel_cards.models import CardAssignment, CardAudit, CardMutation, FuelCard
from app.modules.preferences.models import AccountPreference

WARSAW = ZoneInfo("Europe/Warsaw")


def find_card(session, source, identity, lock=False):
    query = select(FuelCard).where(FuelCard.id == identity, FuelCard.source_account == source)
    if lock:
        query = query.with_for_update()
    card = session.scalar(query)
    if not card:
        raise ApiError(404, "NOT_FOUND", "Karta nie istnieje")
    return card


def audit(session, card, user, action):
    session.add(
        CardAudit(card_id=card.id, actor_id=user.id, action=action, occurred_at=datetime.now(UTC))
    )


def replay(session, card, request_id, candidates):
    import hmac

    mutation = session.get(CardMutation, (card.id, request_id))
    if mutation:
        if not any(hmac.compare_digest(mutation.fingerprint, item) for item in candidates):
            raise ApiError(409, "CARD_REQUEST_CONFLICT", "Identyfikator zapisu ma inne dane")
        return {"id": str(card.id), "version": mutation.result_version}
    return None


def check_version(card, version):
    if card.version != version or card.version >= 2147483646:
        raise ApiError(409, "CARD_VERSION_CONFLICT", "Karta zmieniła się podczas edycji")


def finish(session, card, body, fingerprint):
    session.add(
        CardMutation(
            card_id=card.id,
            request_id=body.request_id,
            fingerprint=fingerprint,
            result_version=card.version,
        )
    )
    session.commit()
    return {"id": str(card.id), "version": card.version}


def apply_fields(session, card, fields, user, now):
    vehicle_id = fields["vehicle_id"]
    if vehicle_id:
        vehicle = session.scalar(
            select(Vehicle)
            .where(
                Vehicle.id == vehicle_id,
                Vehicle.source_account == card.source_account,
                Vehicle.active.is_(True),
            )
            .with_for_update()
        )
        if not vehicle:
            raise ApiError(404, "CARD_VEHICLE_UNAVAILABLE", "Pojazd jest niedostępny")
    if card.vehicle_id != vehicle_id:
        current = session.scalar(
            select(CardAssignment).where(
                CardAssignment.card_id == card.id, CardAssignment.ended_at.is_(None)
            )
        )
        if current:
            current.ended_at, current.ended_by = now, user.id
            session.flush()
        if vehicle_id:
            session.add(
                CardAssignment(
                    card_id=card.id, vehicle_id=vehicle_id, started_at=now, started_by=user.id
                )
            )
    for key, value in fields.items():
        setattr(card, key, value)
    card.identifier_key = card.identifier.casefold()
    card.operator_key = card.operator.casefold()
    card.search_text = " ".join(
        (card.name, card.operator, card.identifier, card.last_four or "")
    ).casefold()
    card.updated_at = now


def card_payload(card, vehicle):
    today = datetime.now(UTC).astimezone(WARSAW).date()
    return {
        "id": str(card.id),
        "identifier": card.identifier,
        "name": card.name,
        "operator": card.operator,
        "last_four": card.last_four,
        "status": card.status,
        "kind": card.kind,
        "expires_on": card.expires_on.isoformat() if card.expires_on else None,
        "expired": bool(card.expires_on and card.expires_on < today),
        "archived": card.archived,
        "vehicle_id": str(card.vehicle_id) if card.vehicle_id else None,
        "vehicle_name": vehicle.name if vehicle else None,
        "license_plate": vehicle.license_plate if vehicle else None,
        "has_pin": card.pin_ciphertext is not None,
        "version": card.version,
        "created_at": aware(card.created_at).isoformat(),
        "updated_at": aware(card.updated_at).isoformat(),
    }


def base_query(source):
    return (
        select(FuelCard, Vehicle)
        .outerjoin(Vehicle, Vehicle.id == FuelCard.vehicle_id)
        .where(FuelCard.source_account == source)
    )


def list_cards(
    session,
    source,
    user,
    q,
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
    include_order=False,
):
    query = base_query(source)
    if q:
        term = (
            "%" + q.casefold().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
        )
        query = query.where(
            or_(
                FuelCard.search_text.like(term, escape="\\"),
                Vehicle.search_name.like(term, escape="\\"),
                Vehicle.search_license_plate.like(term, escape="\\"),
            )
        )
    for column, value in (
        (FuelCard.operator_key, operator.casefold() if operator else None),
        (FuelCard.status, status),
        (FuelCard.kind, kind),
        (FuelCard.archived, archived),
    ):
        if value is not None:
            query = query.where(column == value)
    if assigned is not None:
        query = query.where(
            FuelCard.vehicle_id.is_not(None) if assigned else FuelCard.vehicle_id.is_(None)
        )
    if expired is not None:
        today = datetime.now(UTC).astimezone(WARSAW).date()
        query = query.where(
            FuelCard.expires_on < today
            if expired
            else or_(FuelCard.expires_on >= today, FuelCard.expires_on.is_(None))
        )
    total = session.scalar(select(func.count()).select_from(query.subquery()))
    sorts = {
        "newest": FuelCard.created_at.desc(),
        "oldest": FuelCard.created_at.asc(),
        "expiry-asc": FuelCard.expires_on.asc().nulls_last(),
        "expiry-desc": FuelCard.expires_on.desc().nulls_last(),
    }
    order = [sorts.get(sort, FuelCard.created_at.desc())]
    if sort == "custom":
        preference = session.get(AccountPreference, (user.id, "fuel-cards"))
        identities = preference.value.get(profile, {}).get("order", []) if preference else []
        if identities:
            from uuid import UUID

            order = [
                case(
                    {UUID(value): index for index, value in enumerate(identities)},
                    value=FuelCard.id,
                    else_=len(identities),
                ),
                FuelCard.created_at.desc(),
            ]
    rows = session.execute(
        query.order_by(*order, FuelCard.id).offset((page - 1) * page_size).limit(page_size)
    )
    # The editor needs the slots outside this page/filter too. One extra ID
    # signals that the preference limit would be exceeded.
    order_ids = []
    if include_order:
        order_ids = session.scalars(
            select(FuelCard.id)
            .where(FuelCard.source_account == source)
            .order_by(*order, FuelCard.id)
            .limit(1001)
        ).all()
    return {
        "order_ids": [str(uid) for uid in order_ids],
        "items": [card_payload(*row) for row in rows],
        "total": total,
        "page": page,
        "page_size": page_size,
    }
