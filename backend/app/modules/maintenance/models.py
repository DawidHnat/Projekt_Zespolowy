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
