from datetime import date
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, SecretStr, field_validator, model_validator


class Versioned(BaseModel):
    model_config = ConfigDict(extra="forbid")
    request_id: UUID
    version: int = Field(strict=True, ge=1, le=2147483646)


class CardFields(BaseModel):
    model_config = ConfigDict(extra="forbid")
    identifier: str = Field(strict=True, min_length=1, max_length=100)
    name: str = Field(default="Karta paliwowa", strict=True, min_length=1, max_length=200)
    operator: str = Field(strict=True, min_length=1, max_length=80)
    last_four: str | None = Field(default=None, strict=True, pattern=r"^[0-9]{4}$")
    status: Literal["active", "inactive", "blocked"] = "active"
    kind: Literal["vehicle", "canister", "other"] = "vehicle"
    expires_on: date | None = None
    vehicle_id: UUID | None = None
    archived: bool = Field(default=False, strict=True)

    @field_validator("identifier", "name", "operator")
    @classmethod
    def clean(cls, value):
        value = value.strip()
        if not value:
            raise ValueError("Pole jest wymagane")
        return value

    @field_validator("operator")
    @classmethod
    def known_operator(cls, value):
        return value.upper() if value.casefold() in ("mol", "orlen") else value

    @model_validator(mode="after")
    def valid_assignment(self):
        if self.vehicle_id and (self.kind != "vehicle" or self.archived):
            raise ValueError("Ten rodzaj karty nie może mieć pojazdu")
        if self.expires_on and self.expires_on.year < 1900:
            raise ValueError("Niepoprawna ważność")
        return self


class CardCreate(CardFields):
    request_id: UUID


class CardUpdate(CardFields, Versioned):
    pass


class PinWrite(Versioned):
    pin: SecretStr = Field(min_length=1, max_length=16)
