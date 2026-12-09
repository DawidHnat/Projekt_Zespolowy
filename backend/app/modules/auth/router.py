from datetime import timedelta
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, Field, SecretStr, field_validator
from sqlalchemy import delete
from sqlalchemy.orm import Session

from app.core.database import get_session
from app.core.errors import ApiError
from app.modules.audit.service import record_audit_event
from app.modules.auth.models import LoginAttempt, LoginSession, User, normalize_identifier
from app.modules.auth.policies import can_authenticate
from app.modules.auth.service import (
    COOKIE_NAME,
    aware,
    check_origin,
    current_user,
    digest,
    dummy_hash,
    find_login_user,
    issue_session,
    lock_user,
    now_utc,
    user_payload,
    verify_password,
)

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])


class LoginBody(BaseModel):
    username: str = Field(min_length=1, max_length=254)
    password: SecretStr = Field(min_length=1, max_length=1024)

    @field_validator("username")
    @classmethod
    def valid_username(cls, value: str) -> str:
        if "\x00" in value:
            raise ValueError("Invalid characters in username")
        try:
            value.encode("utf-8")
        except UnicodeEncodeError as exc:
            raise ValueError("Invalid characters in username") from exc
        return value

    @field_validator("password")
    @classmethod
    def valid_password_text(cls, value: SecretStr) -> SecretStr:
        try:
            value.get_secret_value().encode("utf-8")
        except UnicodeEncodeError as exc:
            raise ValueError("Invalid password text") from exc
        return value


def count_attempt(session: Session, key: str, *, limit=10, window_seconds=60):
    now = now_utc()
    # PostgreSQL UPSERT serializes simultaneous attempts for the same bucket.
    if session.bind.dialect.name == "postgresql":
        from sqlalchemy import case
        from sqlalchemy.dialects.postgresql import insert

        statement = insert(LoginAttempt).values(key=key, window_start=now, attempts=1)
        expired = LoginAttempt.window_start <= now - timedelta(seconds=window_seconds)
        statement = statement.on_conflict_do_update(
            index_elements=[LoginAttempt.key],
            set_={
                "window_start": case((expired, now), else_=LoginAttempt.window_start),
                "attempts": case((expired, 1), else_=LoginAttempt.attempts + 1),
            },
        ).returning(LoginAttempt.attempts)
        count = session.scalar(statement)
    else:  # Isolated SQLite unit tests, never the deployed application.
        row = session.get(LoginAttempt, key)
        if not row:
            row = LoginAttempt(key=key, window_start=now, attempts=0)
            session.add(row)
        elif aware(row.window_start) <= now - timedelta(seconds=window_seconds):
            row.window_start, row.attempts = now, 0
        row.attempts += 1
        count = row.attempts
    session.commit()
    if count > limit:
        raise ApiError(429, "RATE_LIMITED", "Zbyt wiele prób. Spróbuj za minutę")


@router.post("/login", dependencies=[Depends(check_origin)])
def login(
    body: LoginBody,
    request: Request,
    response: Response,
    session: Annotated[Session, Depends(get_session)],
):
    identifier = normalize_identifier(body.username)
    count_attempt(session, digest("ip:" + (request.client.host if request.client else "unknown")))
    candidate = find_login_user(session, identifier)
    count_attempt(session, digest("account:" + (candidate.username if candidate else identifier)))
    # Serialize login with changes to credentials, roles and account status.
    user = lock_user(session, candidate.id) if candidate else None
    if user and identifier not in (user.username, normalize_identifier(user.email or "")):
        user = None
    valid = verify_password(
        body.password.get_secret_value(), user.password_hash if user else dummy_hash
    )
    if not valid or not user or not user.active or not can_authenticate(user.role):
        record_audit_event(
            session,
            entity_type="user_session",
            entity_id=user.id if user else UUID(int=0),
            operation="auth.login_failed",
            actor_id=user.id if user else None,
            outcome="denied",
            changes={"action": {"before": None, "after": "login_failed"}},
            request=request,
        )
        session.commit()
        raise ApiError(401, "INVALID_CREDENTIALS", "Niepoprawny login lub hasło")
    now = now_utc()
    session.execute(delete(LoginAttempt).where(LoginAttempt.window_start < now - timedelta(days=1)))
    session.execute(delete(LoginSession).where(LoginSession.expires_at <= now))
    previous = request.cookies.get(COOKIE_NAME)
    if previous:
        row = session.get(LoginSession, digest(previous))
        if row:
            session.delete(row)
    issue_session(request, response, session, user)
    record_audit_event(
        session,
        entity_type="user_session",
        entity_id=user.id,
        operation="auth.login_succeeded",
        actor_id=user.id,
        changes={"action": {"before": None, "after": "login_succeeded"}},
        request=request,
        occurred_at=now,
    )
    session.commit()
    return user_payload(user)


@router.get("/me")
def me(user: Annotated[User, Depends(current_user)]):
    return user_payload(user)


@router.post("/logout", dependencies=[Depends(check_origin)])
def logout(request: Request, response: Response, session: Annotated[Session, Depends(get_session)]):
    token = request.cookies.get(COOKIE_NAME)
    if token:
        row = session.get(LoginSession, digest(token))
        if row:
            uid = row.user_id
            session.delete(row)
            record_audit_event(
                session,
                entity_type="user_session",
                entity_id=uid,
                operation="auth.logout",
                actor_id=uid,
                changes={"action": {"before": "authenticated", "after": "logged_out"}},
                request=request,
            )
            session.commit()
    response.delete_cookie(
        COOKIE_NAME,
        path="/",
        httponly=True,
        secure=request.app.state.settings.cookie_secure,
        samesite="strict",
    )
    return {"ok": True}
