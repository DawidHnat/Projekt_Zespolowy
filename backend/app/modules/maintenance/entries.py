"""SCRUM-92: maintenance history of a vehicle (repairs, tyres, other, oil) with costs.

One shared history with SCRUM-41: every oil change has exactly one linked entry of
category 'oil' (created with the change), whose day and odometer come from the oil
change and are read-only here; cost, workshop, description and documents can be added.
Corrections and archiving keep their trail in the audit log; amounts in different
currencies are summed separately and never converted.
"""

import json
import logging
import re
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID

import anyio
from fastapi import APIRouter, Depends, Query, Request, Response
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.database import get_session
from app.core.errors import ApiError
from app.core.models import Vehicle
from app.modules.audit.service import build_diff, record_audit_event
from app.modules.auth.models import User
from app.modules.auth.service import aware, check_origin, current_user, editor
from app.modules.fleet.documents import (
    VehicleAttachment,
    read_bounded_upload,
    rescan_quarantined_attachments,
)
from app.modules.fleet.sync import account_key
from app.modules.maintenance.models import MaintenanceEntry
from app.modules.maintenance.service import WARSAW

router = APIRouter(prefix="/api/v1/maintenance/entries", tags=["maintenance"])
SessionDep = Annotated[Session, Depends(get_session)]
EditorDep = Annotated[User, Depends(editor)]
ViewerDep = Annotated[User, Depends(current_user)]
Category = Literal["repair", "tyres", "other"]
Odometer = Annotated[Decimal, Field(ge=0, max_digits=14, decimal_places=1, allow_inf_nan=False)]
Amount = Annotated[
    Decimal, Field(ge=0, le=Decimal("99999999.99"), decimal_places=2, allow_inf_nan=False)
]
CURRENCY = re.compile(r"^[A-Z]{3}$")
# ISO 4217 codes used by the fleet; a code outside the list is refused, not guessed
# (the list is a product decision to be confirmed by the PO).
CURRENCIES = ("PLN", "EUR", "USD", "GBP", "CHF", "CZK", "SEK", "NOK", "DKK", "HUF")
OIL_READ_ONLY = {"category", "performed_day", "odometer_km"}


def _today() -> date:
    return datetime.now(UTC).astimezone(WARSAW).date()


def _text(value, *, limit: int, required: bool = False):
    if value is None:
        return None
    if not isinstance(value, str):
        raise ValueError("Podaj tekst")
    text = " ".join(value.split()) if limit <= 200 else value.strip()
    if not text:
        if required:
            raise ValueError("Pole jest wymagane")
        return None
    if len(text) > limit:
        raise ValueError(f"Tekst może mieć najwyżej {limit} znaków")
    return text


class EntryFields(BaseModel):
    model_config = ConfigDict(extra="forbid")
    performed_day: date | None = Field(default=None, ge=date(1900, 1, 1))
    odometer_km: Odometer | None = None
    description: str | None = None
    workshop: str | None = None
    amount: Amount | None = None
    currency: str | None = None

    @field_validator("odometer_km", "amount", mode="before")
    @classmethod
    def no_boolean(cls, value):
        if isinstance(value, bool):
            raise ValueError("Podaj liczbę")
        return value

    @field_validator("description")
    @classmethod
    def clean_description(cls, value):
        return _text(value, limit=2000, required=True)

    @field_validator("workshop")
    @classmethod
    def clean_workshop(cls, value):
        return _text(value, limit=200)

    @field_validator("currency")
    @classmethod
    def clean_currency(cls, value):
        if value is None:
            return None
        text = str(value).strip().upper()
        if not CURRENCY.match(text) or text not in CURRENCIES:
            raise ValueError("Wybierz walutę z listy: " + ", ".join(CURRENCIES))
        return text


class EntryCreate(EntryFields):
    vehicle_id: UUID
    category: Category
    performed_day: date = Field(ge=date(1900, 1, 1))
    description: str

    @model_validator(mode="after")
    def amount_with_currency(self):
        if (self.amount is None) != (self.currency is None):
            raise ValueError("Kwota wymaga waluty, a waluta kwoty")
        return self


class EntryPatch(EntryFields):
    version: int = Field(ge=1)
    category: Category | None = None


class ArchiveBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    version: int = Field(ge=1)
    reason: str | None = None

    @field_validator("reason")
    @classmethod
    def clean_reason(cls, value):
        return _text(value, limit=500)


def _source(request: Request) -> str:
    return account_key(request.app.state.settings.webfleet_account)


def _vehicle(session, source, vehicle_id, *, lock=False) -> Vehicle:
    statement = select(Vehicle).where(Vehicle.id == vehicle_id, Vehicle.source_account == source)
    if lock:
        statement = statement.with_for_update().execution_options(populate_existing=True)
    vehicle = session.scalar(statement)
    if vehicle is None:
        raise ApiError(404, "NOT_FOUND", "Pojazd nie istnieje")
    return vehicle


def _locked_entry(session, source, entry_id) -> tuple[MaintenanceEntry, Vehicle]:
    probe = session.scalar(
        select(MaintenanceEntry)
        .join(Vehicle, Vehicle.id == MaintenanceEntry.vehicle_id)
        .where(MaintenanceEntry.id == entry_id, Vehicle.source_account == source)
    )
    if probe is None:
        raise ApiError(404, "NOT_FOUND", "Wpis serwisowy nie istnieje")
    # Canonical lock order: Vehicle -> MaintenanceEntry.
    vehicle = _vehicle(session, source, probe.vehicle_id, lock=True)
    entry = session.scalar(
        select(MaintenanceEntry)
        .where(MaintenanceEntry.id == entry_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if entry is None or entry.vehicle_id != vehicle.id:
        raise ApiError(409, "VERSION_CONFLICT", "Wpis zmienił się w międzyczasie. Odśwież listę.")
    return entry, vehicle


def _vehicle_writable(vehicle: Vehicle) -> None:
    """An archived vehicle keeps its history read-only, like its documents (SCRUM-59)."""
    if vehicle.archived:
        raise ApiError(
            409,
            "VEHICLE_ARCHIVED",
            "Pojazd jest w archiwum. Historia serwisu jest tylko do odczytu.",
        )


def _snapshot(entry: MaintenanceEntry) -> dict:
    return {
        "vehicle_id": entry.vehicle_id,
        "category": entry.category,
        "performed_day": entry.performed_day,
        "odometer_km": entry.odometer_km,
        "description": entry.description,
        "workshop": entry.workshop,
        "amount": entry.amount,
        "currency": entry.currency,
        "oil_change_id": entry.oil_change_id,
        "archived": entry.archived_at is not None,
        "archived_reason": entry.archived_reason,
        "version": entry.version,
    }


def _audit(session, request, user, entry, operation, changes, now):
    record_audit_event(
        session,
        entity_type="maintenance_entry",
        entity_id=entry.id,
        vehicle_id=entry.vehicle_id,
        operation=operation,
        actor_id=user.id,
        source_account=_source(request),
        changes=changes,
        request=request,
        occurred_at=now,
    )


def _iso(value: datetime | None) -> str | None:
    return aware(value).isoformat() if value else None


def attachment_payload(item: VehicleAttachment) -> dict:
    return {
        "id": str(item.id),
        "name": item.original_name,
        "mime_type": item.mime_type,
        "size_bytes": item.size_bytes,
        "status": item.scan_status,
        "available": item.scan_status == "clean" and item.storage_key is not None,
        "created_at": _iso(item.created_at),
    }


def _names(session, entries) -> dict:
    ids = {
        ident
        for entry in entries
        for ident in (entry.created_by, entry.updated_by, entry.archived_by)
        if ident
    }
    if not ids:
        return {}
    return dict(session.execute(select(User.id, User.display_name).where(User.id.in_(ids))).all())


def entry_payload(session, entry: MaintenanceEntry, attachments=None, names=None) -> dict:
    names = names if names is not None else _names(session, [entry])

    def name(user_id):
        return names.get(user_id) if user_id else None

    if attachments is None:
        attachments = session.scalars(
            select(VehicleAttachment)
            .where(VehicleAttachment.maintenance_entry_id == entry.id)
            .order_by(VehicleAttachment.created_at, VehicleAttachment.id)
        ).all()
    return {
        "id": str(entry.id),
        "vehicle_id": str(entry.vehicle_id),
        "category": entry.category,
        "performed_day": entry.performed_day.isoformat(),
        "odometer_km": float(entry.odometer_km) if entry.odometer_km is not None else None,
        "description": entry.description,
        "workshop": entry.workshop,
        "amount": f"{entry.amount:.2f}" if entry.amount is not None else None,
        "currency": entry.currency,
        "oil_change_id": str(entry.oil_change_id) if entry.oil_change_id else None,
        "archived": {
            "at": _iso(entry.archived_at),
            "reason": entry.archived_reason,
            "by": name(entry.archived_by),
        }
        if entry.archived_at
        else None,
        "attachments": [attachment_payload(item) for item in attachments],
        "version": entry.version,
        "created_at": _iso(entry.created_at),
        "created_by": name(entry.created_by),
        "updated_at": _iso(entry.updated_at),
        "updated_by": name(entry.updated_by),
    }


def create_oil_entry(session, change, user_id, now) -> MaintenanceEntry:
    """The single history entry of an oil change (SCRUM-41), in the same transaction."""
    entry = MaintenanceEntry(
        vehicle_id=change.vehicle_id,
        category="oil",
        performed_day=change.performed_day,
        odometer_km=change.odometer_km,
        description="Wymiana oleju",
        oil_change_id=change.id,
        version=1,
        created_by=user_id,
        created_at=now,
        updated_by=user_id,
        updated_at=now,
    )
    session.add(entry)
    return entry


@router.get("", dependencies=[Depends(current_user)])
def list_entries(
    request: Request,
    session: SessionDep,
    vehicle_id: UUID,
    category: Literal["repair", "tyres", "other", "oil"] | None = None,
    from_day: date | None = None,
    through: date | None = None,
    archived: bool = False,
    page: Annotated[int, Query(ge=1, le=100_000)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 25,
):
    source = _source(request)
    _vehicle(session, source, vehicle_id)
    if from_day and through and through < from_day:
        raise ApiError(422, "VALIDATION_ERROR", "Koniec okresu nie może być przed początkiem")
    conditions = [MaintenanceEntry.vehicle_id == vehicle_id]
    if category:
        conditions.append(MaintenanceEntry.category == category)
    if from_day:
        conditions.append(MaintenanceEntry.performed_day >= from_day)
    if through:
        conditions.append(MaintenanceEntry.performed_day <= through)
    active = MaintenanceEntry.archived_at.is_(None)
    listed = conditions + [MaintenanceEntry.archived_at.is_not(None) if archived else active]
    total = session.scalar(select(func.count()).select_from(MaintenanceEntry).where(*listed))
    entries = session.scalars(
        select(MaintenanceEntry)
        .where(*listed)
        .order_by(MaintenanceEntry.performed_day.desc(), MaintenanceEntry.id)
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    files: dict[UUID, list] = {}
    if entries:
        for item in session.scalars(
            select(VehicleAttachment)
            .where(VehicleAttachment.maintenance_entry_id.in_([entry.id for entry in entries]))
            .order_by(VehicleAttachment.created_at, VehicleAttachment.id)
        ):
            files.setdefault(item.maintenance_entry_id, []).append(item)
    # Costs of every active entry of the filters, per currency (never converted).
    month = func.to_char(MaintenanceEntry.performed_day, "YYYY-MM")
    if session.get_bind().dialect.name == "sqlite":
        month = func.strftime("%Y-%m", MaintenanceEntry.performed_day)
    costed = conditions + [active, MaintenanceEntry.amount.is_not(None)]
    totals = session.execute(
        select(MaintenanceEntry.currency, func.sum(MaintenanceEntry.amount), func.count())
        .where(*costed)
        .group_by(MaintenanceEntry.currency)
        .order_by(MaintenanceEntry.currency)
    ).all()
    months = session.execute(
        select(month.label("month"), MaintenanceEntry.currency, func.sum(MaintenanceEntry.amount))
        .where(*costed)
        .group_by(month, MaintenanceEntry.currency)
        .order_by(month, MaintenanceEntry.currency)
    ).all()
    authors = _names(session, entries)
    without_cost = session.scalar(
        select(func.count())
        .select_from(MaintenanceEntry)
        .where(*conditions, active, MaintenanceEntry.amount.is_(None))
    )
    return {
        # One query for the files and one for the authors of the whole page.
        "items": [
            entry_payload(session, entry, files.get(entry.id, []), authors) for entry in entries
        ],
        "total": total,
        "page": page,
        "page_size": page_size,
        "totals": [
            {"currency": currency, "amount": f"{amount:.2f}", "entries": count}
            for currency, amount, count in totals
        ],
        "months": [
            {"month": key, "currency": currency, "amount": f"{amount:.2f}"}
            for key, currency, amount in months
        ],
        "without_cost": without_cost,
        "limits": {
            "max_file_bytes": request.app.state.settings.upload_max_file_bytes,
            "max_files_per_entry": request.app.state.settings.upload_max_files_per_kind,
        },
    }


@router.post("", status_code=201, dependencies=[Depends(check_origin)])
def create_entry(body: EntryCreate, request: Request, session: SessionDep, user: EditorDep):
    source = _source(request)
    vehicle = _vehicle(session, source, body.vehicle_id, lock=True)
    if vehicle.archived:
        raise ApiError(409, "VEHICLE_ARCHIVED", "Przywróć pojazd przed dodaniem wpisu")
    if body.performed_day > _today():
        raise ApiError(422, "VALIDATION_ERROR", "Data wykonania nie może być w przyszłości")
    now = datetime.now(UTC)
    entry = MaintenanceEntry(
        vehicle_id=vehicle.id,
        category=body.category,
        performed_day=body.performed_day,
        odometer_km=body.odometer_km,
        description=body.description,
        workshop=body.workshop,
        amount=body.amount,
        currency=body.currency,
        version=1,
        created_by=user.id,
        created_at=now,
        updated_by=user.id,
        updated_at=now,
    )
    session.add(entry)
    session.flush()
    _audit(
        session,
        request,
        user,
        entry,
        "maintenance.entry_created",
        build_diff("maintenance_entry", {}, _snapshot(entry)),
        now,
    )
    session.commit()
    return entry_payload(session, entry, [])


@router.patch("/{entry_id}", dependencies=[Depends(check_origin)])
def update_entry(
    entry_id: UUID, body: EntryPatch, request: Request, session: SessionDep, user: EditorDep
):
    entry, vehicle = _locked_entry(session, _source(request), entry_id)
    _vehicle_writable(vehicle)
    if entry.version != body.version:
        raise ApiError(409, "VERSION_CONFLICT", "Wpis zmienił się w międzyczasie. Odśwież listę.")
    if entry.archived_at is not None:
        raise ApiError(409, "ENTRY_ARCHIVED", "Wpis jest w archiwum. Najpierw go przywróć.")
    fields = body.model_fields_set - {"version"}
    if entry.category == "oil" and fields & OIL_READ_ONLY:
        raise ApiError(
            422,
            "OIL_ENTRY_READ_ONLY",
            "Data i przebieg wymiany oleju pochodzą z modułu Serwis i nie podlegają edycji",
        )
    if "description" in fields and body.description is None:
        raise ApiError(422, "VALIDATION_ERROR", "Opis jest wymagany")
    if "performed_day" in fields and (body.performed_day is None or body.performed_day > _today()):
        raise ApiError(422, "VALIDATION_ERROR", "Podaj datę wykonania, nie z przyszłości")
    if "category" in fields and body.category is None:
        raise ApiError(422, "VALIDATION_ERROR", "Wybierz kategorię")
    amount = body.amount if "amount" in fields else entry.amount
    currency = body.currency if "currency" in fields else entry.currency
    if (amount is None) != (currency is None):
        raise ApiError(422, "CURRENCY_REQUIRED", "Kwota wymaga waluty, a waluta kwoty")
    before = _snapshot(entry)
    for field in fields:
        setattr(entry, field, getattr(body, field))
    after = _snapshot(entry)
    if before == after:
        raise ApiError(409, "STATE_UNCHANGED", "Wpis nie zmienił się")
    now = datetime.now(UTC)
    entry.version += 1
    entry.updated_by = user.id
    entry.updated_at = now
    after["version"] = entry.version
    _audit(
        session,
        request,
        user,
        entry,
        "maintenance.entry_updated",
        build_diff("maintenance_entry", before, after),
        now,
    )
    session.commit()
    return entry_payload(session, entry)


def _set_archived(entry_id, body, request, session, user, *, archive: bool):
    entry, vehicle = _locked_entry(session, _source(request), entry_id)
    _vehicle_writable(vehicle)
    if entry.version != body.version:
        raise ApiError(409, "VERSION_CONFLICT", "Wpis zmienił się w międzyczasie. Odśwież listę.")
    if (entry.archived_at is not None) == archive:
        raise ApiError(409, "STATE_UNCHANGED", "Wpis ma już ten stan")
    if archive and entry.category == "oil":
        raise ApiError(
            409,
            "OIL_ENTRY_LINKED",
            "Wpis wymiany oleju jest częścią historii Serwisu i nie trafia do archiwum",
        )
    if archive and not body.reason:
        raise ApiError(422, "REASON_REQUIRED", "Podaj powód archiwizacji wpisu")
    before = _snapshot(entry)
    now = datetime.now(UTC)
    entry.archived_at = now if archive else None
    entry.archived_by = user.id if archive else None
    entry.archived_reason = body.reason if archive else None
    entry.version += 1
    entry.updated_by = user.id
    entry.updated_at = now
    _audit(
        session,
        request,
        user,
        entry,
        "maintenance.entry_archived" if archive else "maintenance.entry_restored",
        build_diff("maintenance_entry", before, _snapshot(entry)),
        now,
    )
    session.commit()
    return entry_payload(session, entry)


@router.post("/{entry_id}/archive", dependencies=[Depends(check_origin)])
def archive_entry(
    entry_id: UUID, body: ArchiveBody, request: Request, session: SessionDep, user: EditorDep
):
    return _set_archived(entry_id, body, request, session, user, archive=True)


@router.post("/{entry_id}/restore", dependencies=[Depends(check_origin)])
def restore_entry(
    entry_id: UUID, body: ArchiveBody, request: Request, session: SessionDep, user: EditorDep
):
    return _set_archived(entry_id, body, request, session, user, archive=False)


def _attachment_count(session, entry_id) -> int:
    return (
        session.scalar(
            select(func.count())
            .select_from(VehicleAttachment)
            .where(VehicleAttachment.maintenance_entry_id == entry_id)
        )
        or 0
    )


@router.post("/{entry_id}/attachments", status_code=201, dependencies=[Depends(check_origin)])
async def upload_attachment(entry_id: UUID, request: Request, user: EditorDep):
    """Invoice or document of an entry: the same validation, scan and private store as
    the vehicle documents (SCRUM-57/59)."""
    from app.modules.fleet.router import _prepare_and_scan_upload

    settings = request.app.state.settings
    source = _source(request)
    raw_name, declared_mime, raw_bytes, _ = await read_bounded_upload(
        request, max_bytes=settings.upload_max_file_bytes
    )
    limit = settings.upload_max_files_per_kind

    def _precheck():
        with request.app.state.sessions() as session:
            entry, vehicle = _locked_entry(session, source, entry_id)
            if entry.archived_at is not None or vehicle.archived:
                raise ApiError(409, "ENTRY_ARCHIVED", "Wpis lub pojazd jest w archiwum")
            if _attachment_count(session, entry.id) >= limit:
                raise ApiError(
                    409, "DOCUMENT_LIMIT_REACHED", f"Wpis ma już najwięcej plików ({limit})"
                )

    await anyio.to_thread.run_sync(_precheck)
    validated, candidate_key, scan_status, scan_code, stored_key = await _prepare_and_scan_upload(
        request,
        kind="service_document",
        raw_name=raw_name,
        declared_mime=declared_mime,
        raw_bytes=raw_bytes,
    )
    if scan_status == "rejected":
        raise ApiError(
            422, "MALWARE_REJECTED", "Plik został odrzucony przez kontrolę bezpieczeństwa"
        )
    store = request.app.state.attachment_store

    def _commit():
        with request.app.state.sessions() as session:
            try:
                entry, vehicle = _locked_entry(session, source, entry_id)
                if entry.archived_at is not None or vehicle.archived:
                    raise ApiError(409, "ENTRY_ARCHIVED", "Wpis lub pojazd jest w archiwum")
                if _attachment_count(session, entry.id) >= limit:
                    raise ApiError(
                        409, "DOCUMENT_LIMIT_REACHED", f"Wpis ma już najwięcej plików ({limit})"
                    )
                if scan_status == "clean" and stored_key:
                    store.promote_to_clean(stored_key)
                now = datetime.now(UTC)
                record = VehicleAttachment(
                    vehicle_id=vehicle.id,
                    kind="service_document",
                    maintenance_entry_id=entry.id,
                    original_name=validated.safe_name,
                    mime_type=validated.mime_type,
                    size_bytes=len(validated.payload),
                    sha256=validated.sha256,
                    storage_key=stored_key,
                    scan_status=scan_status,
                    scan_code=scan_code,
                    width_px=validated.width_px,
                    height_px=validated.height_px,
                    version=1,
                    uploaded_by=user.id,
                    created_at=now,
                    updated_at=now,
                )
                session.add(record)
                session.flush()
                _audit(
                    session,
                    request,
                    user,
                    entry,
                    "maintenance.attachment_added",
                    {"attachment": {"before": None, "after": record.original_name}},
                    now,
                )
                session.commit()
                return attachment_payload(record)
            except Exception:
                session.rollback()
                store.remove(candidate_key)
                raise

    return await anyio.to_thread.run_sync(_commit)


def _attachment(session, source, entry_id, attachment_id):
    record = session.scalar(
        select(VehicleAttachment)
        .join(Vehicle, Vehicle.id == VehicleAttachment.vehicle_id)
        .where(
            VehicleAttachment.id == attachment_id,
            VehicleAttachment.maintenance_entry_id == entry_id,
            VehicleAttachment.kind == "service_document",
            Vehicle.source_account == source,
        )
    )
    if record is None:
        raise ApiError(404, "NOT_FOUND", "Plik wpisu nie istnieje")
    return record


@router.get("/{entry_id}/attachments/{attachment_id}/content")
def download_attachment(
    entry_id: UUID, attachment_id: UUID, request: Request, session: SessionDep, _: ViewerDep
):
    from app.modules.fleet.router import _binary_attachment_headers

    source = _source(request)
    record = _attachment(session, source, entry_id, attachment_id)
    rescan_quarantined_attachments(
        session,
        request.app.state.attachment_store,
        request.app.state.malware_scanner,
        vehicle_id=record.vehicle_id,
    )
    record = _attachment(session, source, entry_id, attachment_id)
    if record.scan_status != "clean" or not record.storage_key:
        raise ApiError(
            409, "FILE_NOT_AVAILABLE", "Plik nie przeszedł jeszcze pozytywnej weryfikacji skanera"
        )
    try:
        content = request.app.state.attachment_store.read_clean(record.storage_key)
    except FileNotFoundError:
        raise ApiError(404, "NOT_FOUND", "Plik wpisu jest niedostępny") from None
    return Response(
        content=content,
        media_type=record.mime_type,
        headers=_binary_attachment_headers(
            record.original_name, inline=False, etag=f'"service-v{record.version}"'
        ),
    )


@router.delete("/{entry_id}/attachments/{attachment_id}", dependencies=[Depends(check_origin)])
def delete_attachment(
    entry_id: UUID, attachment_id: UUID, request: Request, session: SessionDep, user: EditorDep
):
    source = _source(request)
    entry, vehicle = _locked_entry(session, source, entry_id)
    _vehicle_writable(vehicle)
    if entry.archived_at is not None:
        raise ApiError(409, "ENTRY_ARCHIVED", "Wpis jest w archiwum. Najpierw go przywróć.")
    record = _attachment(session, source, entry_id, attachment_id)
    storage_key = record.storage_key
    now = datetime.now(UTC)
    _audit(
        session,
        request,
        user,
        entry,
        "maintenance.attachment_removed",
        {"attachment": {"before": record.original_name, "after": None}},
        now,
    )
    session.delete(record)
    session.commit()
    try:
        request.app.state.attachment_store.remove(storage_key)
    except OSError:
        # The record is gone and the file is unreachable through the API; the stored
        # bytes are left for the storage cleanup instead of failing the request.
        logging.getLogger("fleet_flow.maintenance").warning(
            json.dumps(
                {"event": "service_document_remove_failed", "attachment": str(attachment_id)}
            )
        )
    return {"ok": True}
