from datetime import date
from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

Odometer = Annotated[Decimal, Field(ge=0, max_digits=14, decimal_places=1, allow_inf_nan=False)]


class Mutation(BaseModel):
    model_config = ConfigDict(extra="forbid")
    version: int = Field(strict=True, ge=0, le=2147483646)
    request_id: UUID


class IntervalUpdate(Mutation):
    interval_km: Odometer = Field(gt=0)
    interval_days: int = Field(strict=True, gt=0, le=36500)

    @field_validator("interval_km", mode="before")
    @classmethod
    def no_boolean(cls, value):
        if isinstance(value, bool):
            raise ValueError("Interwał musi być liczbą")
        return value


class ChangeCreate(Mutation):
    performed_day: date = Field(ge=date(1900, 1, 1))
    odometer_km: Odometer
    scope: Literal["oil"] = "oil"

    @field_validator("odometer_km", mode="before")
    @classmethod
    def no_boolean(cls, value):
        if isinstance(value, bool):
            raise ValueError("Przebieg musi być liczbą")
        return value
