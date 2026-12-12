"""Bounded browser upload using the same parser and transaction as the operator tool."""

import base64
import binascii
import hashlib
import json
from dataclasses import replace
from typing import Annotated
from uuid import UUID

from fastapi import Depends, Request
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from app.core.database import get_session
from app.core.errors import ApiError
from app.modules.auth.models import User
from app.modules.auth.service import check_origin, editor
from app.modules.fleet.sync import account_key
from app.modules.trips.file_import import commit, preview
from app.modules.trips.file_parser import (
    MAX_FILE_BYTES,
    MAX_FILES,
    MAX_TOTAL_BYTES,
    ReportError,
    read_reports,
)
from app.modules.trips.file_routes import router

MAX_BODY = 28_000_000


class OmittedRow(BaseModel):
    model_config = ConfigDict(extra="forbid")
    file: int = Field(strict=True, ge=1, le=MAX_FILES)
    row: int = Field(strict=True, ge=2, le=100_000)


class Upload(BaseModel):
    model_config = ConfigDict(extra="forbid")
    files: list[str] = Field(min_length=1, max_length=MAX_FILES)
    mapping: dict[str, UUID] = Field(default_factory=dict, max_length=1000)
    omitted: list[OmittedRow] = Field(default_factory=list, max_length=50_000)
    expected_plan: str | None = Field(default=None, pattern=r"^[a-f0-9]{64}$")


async def upload_body(request):
    if request.headers.get("content-type", "").split(";")[0] != "application/json":
        raise ApiError(415, "TRIP_FILE_INVALID", "Wybierz raport XLSX")
    body = bytearray()
    async for chunk in request.stream():
        if len(body) + len(chunk) > MAX_BODY:
            raise ApiError(413, "IMPORT_LIMIT", "Przekroczono limit importu")
        body.extend(chunk)
    try:
        return Upload.model_validate_json(body)
    except ValidationError:
        # Never echo uploaded cells or base64 content in validation errors.
        raise ApiError(
            422, "TRIP_FILE_INVALID", "Niepoprawny plik lub ustawienia importu"
        ) from None


def uploaded_report(body):
    contents, total = [], 0
    for encoded in body.files:
        if len(encoded) > 4 * ((MAX_FILE_BYTES + 2) // 3):
            raise ReportError("IMPORT_LIMIT")
        try:
            content = base64.b64decode(encoded, validate=True)
        except (ValueError, binascii.Error):
            raise ReportError("INVALID_WORKBOOK") from None
        total += len(content)
        if len(content) > MAX_FILE_BYTES or total > MAX_TOTAL_BYTES:
            raise ReportError("IMPORT_LIMIT")
        contents.append(content)
    report = read_reports(contents)
    omitted = {(item.file, item.row) for item in body.omitted}
    available = {(row.file, row.row) for row in report.rows} | {
        (error["file"], error["row"]) for error in report.errors
    }
    if not omitted <= available:
        raise ReportError("UNKNOWN_OMITTED_ROW")
    if omitted:
        identity = [hashlib.sha256(content).hexdigest() for content in contents]
        digest = hashlib.sha256(json.dumps([identity, sorted(omitted)]).encode()).hexdigest()
        report = replace(
            report,
            digest=digest,
            rows=tuple(row for row in report.rows if (row.file, row.row) not in omitted),
            errors=tuple(e for e in report.errors if (e["file"], e["row"]) not in omitted),
        )
    return report, len(omitted)


def process_upload(body, session, source, user, save):
    try:
        report, omitted = uploaded_report(body)
        mapping = {label: str(identity) for label, identity in body.mapping.items()}
        if save:
            if not body.expected_plan:
                raise ReportError("PREVIEW_REQUIRED")
            result = commit(
                session,
                source,
                report,
                actor=user,
                expected_plan=body.expected_plan,
                mapping=mapping,
            )
            session.commit()
            return {**result, "omitted_rows": omitted}
        plan = preview(session, source, report, mapping=mapping)
        return {
            "plan_sha256": plan["plan_sha256"],
            "summary": plan["summary"],
            "vehicles": plan["vehicles"],
            "errors": plan["errors"][:200],
            "unmatched": plan["unmatched"],
            "omitted_rows": omitted,
            "can_commit": not plan["errors"] and not plan["unmatched"] and bool(plan["_actions"]),
        }
    except ReportError as error:
        session.rollback()
        code = str(error)
        raise ApiError(
            409 if code in {"PREVIEW_CHANGED", "IMPORT_BUSY"} else 422,
            code,
            "Sprawdź pliki i ponownie przygotuj podgląd importu",
        ) from None


@router.post("/preview", dependencies=[Depends(check_origin)])
async def preview_upload(
    request: Request,
    session: Annotated[Session, Depends(get_session)],
    user: Annotated[User, Depends(editor)],
):
    body = await upload_body(request)
    source = account_key(request.app.state.settings.webfleet_account)
    return await run_in_threadpool(process_upload, body, session, source, user, False)


@router.post("/commit", dependencies=[Depends(check_origin)])
async def commit_upload(
    request: Request,
    session: Annotated[Session, Depends(get_session)],
    user: Annotated[User, Depends(editor)],
):
    body = await upload_body(request)
    source = account_key(request.app.state.settings.webfleet_account)
    return await run_in_threadpool(process_upload, body, session, source, user, True)
