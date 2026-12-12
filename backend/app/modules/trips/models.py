"""Imported trip facts and local annotations have separate owners and storage."""

from datetime import date, datetime
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Numeric,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.models import Base


class Trip(Base):
    __tablename__ = "trips"
    __table_args__ = (
        UniqueConstraint("vehicle_id", "external_uid"),
        Index("ix_trips_vehicle_start", "vehicle_id", "start_at"),
        CheckConstraint("end_at IS NULL OR end_at >= start_at", name="ck_trips_time_order"),
        CheckConstraint(
            "distance_km IS NULL OR (distance_km >= 0 AND distance_km <= 99999999999.999)",
            name="ck_trips_distance",
        ),
        CheckConstraint("origin IN ('webfleet', 'manual')", name="ck_trips_origin"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    vehicle_id: Mapped[UUID] = mapped_column(ForeignKey("vehicles.id"))
    external_uid: Mapped[str] = mapped_column(String(200))
    start_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    end_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    distance_km: Mapped[Decimal | None] = mapped_column(Numeric(14, 3))
    start_address: Mapped[str | None] = mapped_column(String(500))
    end_address: Mapped[str | None] = mapped_column(String(500))
    driver_id: Mapped[UUID | None] = mapped_column(ForeignKey("drivers.id"))
    # Set when a later complete report no longer lists the trip; the record is kept.
    withdrawn_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # SCRUM-71: a manual mileage entry is local data and never touched by the importer.
    origin: Mapped[str] = mapped_column(String(10), default="webfleet", server_default="webfleet")
    # SCRUM-72: a manual entry may omit its start time; start_at then holds 00:00 only as
    # a placeholder for the day, and continuity must not compare it as a real time.
    start_time_known: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")


class TripAnnotation(Base):
    __tablename__ = "trip_annotations"
    __table_args__ = (
        CheckConstraint("version >= 2", name="ck_trip_annotations_version"),
        CheckConstraint(
            "distance_km IS NULL OR (distance_km >= 0 AND distance_km <= 99999999999.999)",
            name="ck_trip_annotations_distance",
        ),
        Index("ix_trip_annotations_driver_id", "driver_id"),
    )
    trip_id: Mapped[UUID] = mapped_column(ForeignKey("trips.id"), primary_key=True)
    driver_id: Mapped[UUID | None] = mapped_column(ForeignKey("drivers.id"))
    purpose: Mapped[str | None] = mapped_column(String(200))
    description: Mapped[str | None] = mapped_column(String(2000))
    # SCRUM-71: local corrections of a WEBFLEET trip; the raw trip row stays unchanged.
    start_label: Mapped[str | None] = mapped_column(String(500))
    end_label: Mapped[str | None] = mapped_column(String(500))
    distance_km: Mapped[Decimal | None] = mapped_column(Numeric(14, 3))
    # Excluded from the mileage log and its sums; the entry and the raw trip are kept.
    excluded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    excluded_by: Mapped[UUID | None] = mapped_column(ForeignKey("users.id"))
    excluded_reason: Mapped[str | None] = mapped_column(String(500))
    version: Mapped[int]
    updated_by: Mapped[UUID] = mapped_column(ForeignKey("users.id"))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class TripLedgerOrder(Base):
    """SCRUM-72: shared order of the mileage log of one vehicle in one month.

    Holds stable trip ids only; time, distance and places of the trips never change.
    Trips missing from the list (new, moved in) are placed chronologically on read.
    """

    __tablename__ = "trip_ledger_orders"
    __table_args__ = (CheckConstraint("version >= 1", name="ck_trip_ledger_orders_version"),)
    vehicle_id: Mapped[UUID] = mapped_column(
        ForeignKey("vehicles.id", ondelete="CASCADE"), primary_key=True
    )
    month: Mapped[str] = mapped_column(String(7), primary_key=True)
    trip_ids: Mapped[list] = mapped_column(JSON)
    version: Mapped[int]
    updated_by: Mapped[UUID | None] = mapped_column(ForeignKey("users.id"))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class TripStop(Base):
    __tablename__ = "trip_stops"
    __table_args__ = (CheckConstraint("end_at >= start_at", name="ck_trip_stop_time_order"),)
    vehicle_id: Mapped[UUID] = mapped_column(ForeignKey("vehicles.id"), primary_key=True)
    start_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), primary_key=True)
    end_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    duration_seconds: Mapped[int]
    latitude: Mapped[float | None]
    longitude: Mapped[float | None]
    address: Mapped[str | None] = mapped_column(String(500))
    # Set when a later complete report no longer lists the stop; the record is kept.
    withdrawn_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class TripHistoryDay(Base):
    __tablename__ = "trip_history_days"
    vehicle_id: Mapped[UUID] = mapped_column(ForeignKey("vehicles.id"), primary_key=True)
    report_day: Mapped[date] = mapped_column(primary_key=True)
    imported_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    error_code: Mapped[str | None] = mapped_column(String(80))


class TripHistorySource(Base):
    __tablename__ = "trip_history_sources"
    source_account: Mapped[str] = mapped_column(String(64), primary_key=True)
    next_attempt_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class TripDictionaryEntry(Base):
    __tablename__ = "trip_dictionary_entries"
    __table_args__ = (
        UniqueConstraint(
            "source_account",
            "kind",
            "normalized_name",
            name="uq_trip_dict_account_kind_name",
        ),
        CheckConstraint("kind IN ('place', 'purpose')", name="ck_trip_dict_kind"),
        CheckConstraint("version >= 1", name="ck_trip_dict_version"),
        Index("ix_trip_dict_account_kind_archived", "source_account", "kind", "archived"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    source_account: Mapped[str] = mapped_column(String(64))
    kind: Mapped[str] = mapped_column(String(16))
    name: Mapped[str] = mapped_column(String(200))
    normalized_name: Mapped[str] = mapped_column(String(200))
    address: Mapped[str | None] = mapped_column(String(500))
    archived: Mapped[bool] = mapped_column(Boolean, default=False)
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    version: Mapped[int] = mapped_column(default=1)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    updated_by: Mapped[UUID] = mapped_column(ForeignKey("users.id"))


class TripFileImport(Base):
    """Immutable receipt of one operator-approved set of reports; no raw workbook."""

    __tablename__ = "trip_file_imports"
    __table_args__ = (
        UniqueConstraint("source_account", "content_hash", name="uq_trip_file_import_content"),
        CheckConstraint("report_year = 2026", name="ck_trip_file_import_year"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    source_account: Mapped[str] = mapped_column(String(64), index=True)
    content_hash: Mapped[str] = mapped_column(String(64))
    report_year: Mapped[int]
    created_by: Mapped[UUID] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    first_day: Mapped[date]
    last_day: Mapped[date]
    summary: Mapped[dict] = mapped_column(JSON)


class TripFileEntry(Base):
    """Provenance retained when an API report adopts the same trip UUID."""

    __tablename__ = "trip_file_entries"
    trip_id: Mapped[UUID] = mapped_column(
        ForeignKey("trips.id", ondelete="CASCADE"), primary_key=True
    )
    import_id: Mapped[UUID] = mapped_column(ForeignKey("trip_file_imports.id"), index=True)
    natural_key: Mapped[str] = mapped_column(String(64), unique=True)
    source_hash: Mapped[str] = mapped_column(String(64))
    source_values: Mapped[dict] = mapped_column(JSON)
    issues: Mapped[list] = mapped_column(JSON)
