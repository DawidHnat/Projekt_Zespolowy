import os

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.pool import StaticPool

from app.core.models import Base
from app.core.settings import Settings
from app.main import create_app
from app.modules.auth.models import User
from app.modules.auth.service import password_hasher


@pytest.fixture
def application():
    engine = create_engine(
        "sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False}
    )
    Base.metadata.create_all(engine)
    app = create_app(Settings("sqlite://"), engine=engine)
    with app.state.sessions() as session:
        session.add(
            User(
                username="test-user",
                display_name="Osoba testowa",
                role="admin",
                password_hash=password_hasher.hash("synthetic-test-password"),
            )
        )
        session.commit()
    with TestClient(app) as client:
        yield app, client


@pytest.fixture
def logged_in(application):
    app, client = application
    response = client.post(
        "/api/v1/auth/login",
        headers={"Origin": "http://127.0.0.1:5173"},
        json={"username": "test-user", "password": "synthetic-test-password"},
    )
    assert response.status_code == 200
    return app, client


def _purge_postgres_audit_events() -> None:
    url = os.environ.get("TEST_DATABASE_URL", "")
    if not url.startswith("postgresql"):
        return
    assert make_url(url).database.startswith("fleet_flow_test"), "Refusing a non-test database"
    engine = create_engine(url)
    try:
        with engine.begin() as conn:
            has_table = conn.execute(
                text("SELECT to_regclass('public.audit_events') IS NOT NULL")
            ).scalar()
            if not has_table:
                return
            has_rows = conn.execute(text("SELECT EXISTS (SELECT 1 FROM audit_events)")).scalar()
            if not has_rows:
                return
            has_role = conn.execute(
                text(
                    "SELECT EXISTS ("
                    "SELECT 1 FROM pg_roles WHERE rolname = 'fleet_flow_audit_retention'"
                    ")"
                )
            ).scalar()
            if has_role:
                conn.execute(text("GRANT fleet_flow_audit_retention TO CURRENT_USER"))
                conn.execute(text("SET LOCAL ROLE fleet_flow_audit_retention"))
            conn.execute(text("SET LOCAL fleet_flow.audit_maintenance = 'allow'"))
            conn.execute(text("DELETE FROM audit_events"))
            if has_role:
                conn.execute(text("RESET ROLE"))
    finally:
        engine.dispose()


@pytest.fixture(autouse=True)
def clean_postgres_audit_events():
    _purge_postgres_audit_events()
    yield
    _purge_postgres_audit_events()


@pytest.fixture
def postgres_logged_in():
    """Use migrated local PostgreSQL with savepoints; roll back all fixture writes."""
    from uuid import uuid4

    from sqlalchemy.orm import sessionmaker

    url = os.environ.get("TEST_DATABASE_URL", "")
    if not url.startswith("postgresql"):
        pytest.skip("Requires an isolated PostgreSQL TEST_DATABASE_URL")
    parsed = make_url(url)
    assert parsed.host in ("127.0.0.1", "localhost")
    assert parsed.database.startswith("fleet_flow_test")
    engine = create_engine(url)
    suffix = uuid4().hex
    try:
        with engine.connect() as connection:
            transaction = connection.begin()
            try:
                app = create_app(Settings(url, webfleet_account=f"fixture-{suffix}"), engine=engine)
                app.state.sessions = sessionmaker(
                    connection, expire_on_commit=False, join_transaction_mode="create_savepoint"
                )
                username = f"fixture-{suffix}"
                password = "synthetic-postgres-only-password"
                with app.state.sessions() as session:
                    session.add(
                        User(
                            username=username,
                            display_name="Synthetic PostgreSQL reviewer",
                            role="admin",
                            password_hash=password_hasher.hash(password),
                        )
                    )
                    session.commit()
                with TestClient(app) as client:
                    response = client.post(
                        "/api/v1/auth/login",
                        headers={"Origin": "http://127.0.0.1:5173"},
                        json={"username": username, "password": password},
                    )
                    assert response.status_code == 200
                    yield app, client
            finally:
                transaction.rollback()
    finally:
        engine.dispose()
