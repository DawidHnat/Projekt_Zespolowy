from datetime import date, datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    JSON,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.models import Base


class FuelPurchase(Base):
    __tablename__ = "fuel_purchases"
    __table_args__ = (
        UniqueConstraint("source_account", "source_key", name="uq_fuel_purchase_source"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    source_account: Mapped[str] = mapped_column(String(64), index=True)
    source_key: Mapped[str] = mapped_column(String(64))
    source_file_hash: Mapped[str] = mapped_column(String(64))
    source_row: Mapped[int] = mapped_column(Integer)
    card_id: Mapped[UUID] = mapped_column(ForeignKey("fuel_cards.id"), index=True)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    facts: Mapped[dict] = mapped_column(JSON)
    imported_by: Mapped[UUID] = mapped_column(ForeignKey("users.id"))
    imported_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class FuelCard(Base):
    __tablename__ = "fuel_cards"
    __table_args__ = (
        UniqueConstraint("source_account", "identifier_key", name="uq_fuel_card_identifier"),
        CheckConstraint("version >= 1"),
        CheckConstraint("kind IN ('vehicle','canister','other')"),
        CheckConstraint("status IN ('active','inactive','blocked')"),
        CheckConstraint("kind = 'vehicle' OR vehicle_id IS NULL"),
        CheckConstraint("last_four IS NULL OR length(last_four) = 4"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    source_account: Mapped[str] = mapped_column(String(64), index=True)
    identifier: Mapped[str] = mapped_column(String(100))
    identifier_key: Mapped[str] = mapped_column(String(300))
    name: Mapped[str] = mapped_column(String(200))
    operator: Mapped[str] = mapped_column(String(80))
    operator_key: Mapped[str] = mapped_column(String(240))
    last_four: Mapped[str | None] = mapped_column(String(4))
    status: Mapped[str] = mapped_column(String(10))
    kind: Mapped[str] = mapped_column(String(10))
    expires_on: Mapped[date | None] = mapped_column(Date)
    vehicle_id: Mapped[UUID | None] = mapped_column(ForeignKey("vehicles.id"))
    archived: Mapped[bool] = mapped_column(default=False)
    version: Mapped[int] = mapped_column(default=1)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    search_text: Mapped[str] = mapped_column(Text)
    pin_ciphertext: Mapped[str | None] = mapped_column(Text)


class CardAssignment(Base):
    __tablename__ = "fuel_card_assignments"
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    card_id: Mapped[UUID] = mapped_column(ForeignKey("fuel_cards.id"), index=True)
    vehicle_id: Mapped[UUID] = mapped_column(ForeignKey("vehicles.id"))
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    started_by: Mapped[UUID] = mapped_column(ForeignKey("users.id"))
    ended_by: Mapped[UUID | None] = mapped_column(ForeignKey("users.id"))


Index(
    "uq_fuel_card_open_assignment",
    CardAssignment.card_id,
    unique=True,
    postgresql_where=CardAssignment.ended_at.is_(None),
    sqlite_where=CardAssignment.ended_at.is_(None),
)


class CardAudit(Base):
    __tablename__ = "fuel_card_audit"
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    card_id: Mapped[UUID] = mapped_column(ForeignKey("fuel_cards.id"), index=True)
    actor_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"))
    action: Mapped[str] = mapped_column(String(32))
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class CardMutation(Base):
    __tablename__ = "fuel_card_mutations"
    card_id: Mapped[UUID] = mapped_column(ForeignKey("fuel_cards.id"), primary_key=True)
    request_id: Mapped[UUID] = mapped_column(primary_key=True)
    fingerprint: Mapped[str] = mapped_column(String(64))
    result_version: Mapped[int]
