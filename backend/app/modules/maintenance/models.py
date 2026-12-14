"""Local oil maintenance; provider measurements are never modified."""

from datetime import date, datetime
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Numeric,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.models import Base


class OilPlan(Base):
    __tablename__ = "oil_plans"
    __table_args__ = (
        CheckConstraint("interval_km > 0 AND interval_days > 0 AND interval_days <= 36500"),
        CheckConstraint("version >= 1"),
    )
    vehicle_id: Mapped[UUID] = mapped_column(ForeignKey("vehicles.id"), primary_key=True)
    interval_km: Mapped[Decimal] = mapped_column(Numeric(14, 1), default=10000)
    interval_days: Mapped[int] = mapped_column(default=365)
    version: Mapped[int] = mapped_column(default=1)
    last_day: Mapped[date | None] = mapped_column(Date)
    last_odometer_km: Mapped[Decimal | None] = mapped_column(Numeric(14, 1))


class OilChange(Base):
    __tablename__ = "oil_changes"
    __table_args__ = (
        UniqueConstraint("vehicle_id", "performed_day"),
        CheckConstraint("odometer_km >= 0"),
        CheckConstraint("scope = 'oil'"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    vehicle_id: Mapped[UUID] = mapped_column(ForeignKey("vehicles.id"), index=True)
    performed_day: Mapped[date] = mapped_column(Date)
    odometer_km: Mapped[Decimal] = mapped_column(Numeric(14, 1))
    scope: Mapped[str] = mapped_column(String(10), default="oil")
    author_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"))
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class OilMutation(Base):
    __tablename__ = "oil_mutations"
    vehicle_id: Mapped[UUID] = mapped_column(ForeignKey("vehicles.id"), primary_key=True)
    request_id: Mapped[UUID] = mapped_column(primary_key=True)
    fingerprint: Mapped[str] = mapped_column(String(64))
    result_version: Mapped[int]


class MaintenanceEntry(Base):
    """SCRUM-92: one service event of a vehicle with its cost; the oil change of SCRUM-41
    has exactly one linked entry (category 'oil'), so the same work is never counted twice.
    """

    __tablename__ = "maintenance_entries"
    __table_args__ = (
        CheckConstraint(
            "category IN ('repair', 'tyres', 'other', 'oil')", name="ck_maintenance_category"
        ),
        CheckConstraint("odometer_km IS NULL OR odometer_km >= 0", name="ck_maintenance_odometer"),
        CheckConstraint(
            "amount IS NULL OR (amount >= 0 AND amount <= 99999999.99)",
            name="ck_maintenance_amount",
        ),
        CheckConstraint(
            "(amount IS NULL) = (currency IS NULL)", name="ck_maintenance_amount_currency"
        ),
        CheckConstraint(
            "(category = 'oil') = (oil_change_id IS NOT NULL)", name="ck_maintenance_oil_link"
        ),
        CheckConstraint("version >= 1", name="ck_maintenance_version"),
        UniqueConstraint("oil_change_id", name="uq_maintenance_oil_change"),
        # Target of the composite FK of service documents (entry and vehicle together).
        UniqueConstraint("id", "vehicle_id", name="uq_maintenance_entry_vehicle"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    vehicle_id: Mapped[UUID] = mapped_column(ForeignKey("vehicles.id"), index=True)
    category: Mapped[str] = mapped_column(String(10))
    performed_day: Mapped[date] = mapped_column(Date)
    odometer_km: Mapped[Decimal | None] = mapped_column(Numeric(14, 1))
    description: Mapped[str] = mapped_column(String(2000))
    workshop: Mapped[str | None] = mapped_column(String(200))
    amount: Mapped[Decimal | None] = mapped_column(Numeric(10, 2))
    currency: Mapped[str | None] = mapped_column(String(3))
    oil_change_id: Mapped[UUID | None] = mapped_column(ForeignKey("oil_changes.id"))
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    archived_by: Mapped[UUID | None] = mapped_column(ForeignKey("users.id"))
    archived_reason: Mapped[str | None] = mapped_column(String(500))
    version: Mapped[int] = mapped_column(default=1)
    created_by: Mapped[UUID | None] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    updated_by: Mapped[UUID | None] = mapped_column(ForeignKey("users.id"))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
