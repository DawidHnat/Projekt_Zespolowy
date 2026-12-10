"""Manual dictionary of named places and trip purposes (SCRUM-90)."""

from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.database import get_session
from app.core.errors import ApiError
from app.modules.auth.models import User
from app.modules.auth.service import current_user, editor, now_utc
from app.modules.fleet.service import timestamp
from app.modules.fleet.sync import account_key
from app.modules.trips.models import TripDictionaryEntry

router = APIRouter(prefix="/api/v1/trips/dictionary", tags=["trips"])
SessionDep = Annotated[Session, Depends(get_session)]
DictionaryKind = Literal["place", "purpose"]


def _clean_single_line(value: str | None, *, required: bool) -> str | None:
    if value is None:
        if required:
            raise ValueError("Value is required")
        return None
    for char in value:
        if ord(char) < 32 or 0xD800 <= ord(char) <= 0xDFFF:
            raise ValueError("Invalid characters")
    cleaned = " ".join(value.strip().split())
    if not cleaned:
        if required:
            raise ValueError("Value cannot be empty")
        return None
    return cleaned


class DictionaryCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kind: DictionaryKind
    name: str = Field(min_length=1, max_length=200)
    address: str | None = Field(default=None, max_length=500)

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str) -> str:
        cleaned = _clean_single_line(value, required=True)
        assert cleaned is not None
        return cleaned

    @field_validator("address")
    @classmethod
    def validate_address(cls, value: str | None) -> str | None:
        return _clean_single_line(value, required=False)


class DictionaryPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str | None = Field(default=None, max_length=200)
    address: str | None = Field(default=None, max_length=500)
    archived: bool | None = None
    version: int = Field(strict=True, ge=1, le=2147483646)

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return _clean_single_line(value, required=True)

    @field_validator("address")
    @classmethod
    def validate_address(cls, value: str | None) -> str | None:
        return _clean_single_line(value, required=False)

    @model_validator(mode="after")
    def has_changes(self):
        if not {"name", "address", "archived"} & self.model_fields_set:
            raise ValueError("At least one field is required")
        if "name" in self.model_fields_set and self.name is None:
            raise ValueError("Name cannot be empty")
        return self


def _serialize(entry: TripDictionaryEntry) -> dict:
    return {
        "id": str(entry.id),
        "kind": entry.kind,
        "name": entry.name,
        "address": entry.address,
        "archived": entry.archived,
        "archived_at": timestamp(entry.archived_at),
        "version": entry.version,
        "updated_at": timestamp(entry.updated_at),
    }


def _duplicate_exists(
    session: Session,
    source: str,
    kind: str,
    normalized_name: str,
    *,
    exclude_id: UUID | None = None,
) -> bool:
    query = select(TripDictionaryEntry.id).where(
        TripDictionaryEntry.source_account == source,
        TripDictionaryEntry.kind == kind,
        TripDictionaryEntry.normalized_name == normalized_name,
    )
    if exclude_id is not None:
        query = query.where(TripDictionaryEntry.id != exclude_id)
    return session.scalar(query) is not None


@router.get("", dependencies=[Depends(current_user)])
def list_dictionary_entries(
    request: Request,
    session: SessionDep,
    kind: DictionaryKind | None = None,
    q: Annotated[str, Query(max_length=100)] = "",
    include_archived: bool = False,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=500)] = 200,
):
    source = account_key(request.app.state.settings.webfleet_account)
    filters = [TripDictionaryEntry.source_account == source]
    if kind is not None:
        filters.append(TripDictionaryEntry.kind == kind)
    if not include_archived:
        filters.append(TripDictionaryEntry.archived.is_(False))
    term = " ".join(q.strip().split())
    if term:
        escaped = term.casefold().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        pattern = f"%{escaped}%"
        filters.append(
            or_(
                TripDictionaryEntry.normalized_name.like(pattern, escape="\\"),
                TripDictionaryEntry.address.ilike(pattern, escape="\\"),
            )
        )
    total = session.scalar(select(func.count()).select_from(TripDictionaryEntry).where(*filters))
    entries = session.scalars(
        select(TripDictionaryEntry)
        .where(*filters)
        .order_by(
            TripDictionaryEntry.archived.asc(),
            TripDictionaryEntry.normalized_name.asc(),
            TripDictionaryEntry.id.asc(),
        )
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return {
        "items": [_serialize(entry) for entry in entries],
        "page": page,
        "page_size": page_size,
        "total": int(total or 0),
    }


@router.post("", status_code=201)
def create_dictionary_entry(
    payload: DictionaryCreate,
    request: Request,
    session: SessionDep,
    user: Annotated[User, Depends(editor)],
):
    source = account_key(request.app.state.settings.webfleet_account)
    normalized = payload.name.casefold()
    if _duplicate_exists(session, source, payload.kind, normalized):
        raise ApiError(409, "DUPLICATE_ENTRY", "Wpis o takiej nazwie już istnieje w słowniku")
    now = now_utc()
    entry = TripDictionaryEntry(
        source_account=source,
        kind=payload.kind,
        name=payload.name,
        normalized_name=normalized,
        address=payload.address if payload.kind == "place" else None,
        archived=False,
        archived_at=None,
        version=1,
        created_at=now,
        updated_at=now,
        updated_by=user.id,
    )
    session.add(entry)
    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        raise ApiError(
            409, "DUPLICATE_ENTRY", "Wpis o takiej nazwie już istnieje w słowniku"
        ) from None
    session.refresh(entry)
    return _serialize(entry)


@router.patch("/{entry_id}")
def update_dictionary_entry(
    entry_id: UUID,
    payload: DictionaryPatch,
    request: Request,
    session: SessionDep,
    user: Annotated[User, Depends(editor)],
):
    source = account_key(request.app.state.settings.webfleet_account)
    entry = session.scalar(
        select(TripDictionaryEntry)
        .where(
            TripDictionaryEntry.id == entry_id,
            TripDictionaryEntry.source_account == source,
        )
        .with_for_update()
    )
    if entry is None:
        raise ApiError(404, "NOT_FOUND", "Wpis słownika nie istnieje")
    if entry.version != payload.version:
        raise ApiError(409, "VERSION_CONFLICT", "Wpis słownika został już zmieniony")
    now = now_utc()
    if "name" in payload.model_fields_set and payload.name is not None:
        normalized = payload.name.casefold()
        if _duplicate_exists(session, source, entry.kind, normalized, exclude_id=entry.id):
            raise ApiError(409, "DUPLICATE_ENTRY", "Wpis o takiej nazwie już istnieje w słowniku")
        entry.name = payload.name
        entry.normalized_name = normalized
    if "address" in payload.model_fields_set and entry.kind == "place":
        entry.address = payload.address
    if "archived" in payload.model_fields_set and payload.archived is not None:
        entry.archived = payload.archived
        entry.archived_at = now if payload.archived else None
    entry.version += 1
    entry.updated_at = now
    entry.updated_by = user.id
    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        raise ApiError(
            409, "DUPLICATE_ENTRY", "Wpis o takiej nazwie już istnieje w słowniku"
        ) from None
    session.refresh(entry)
    return _serialize(entry)
