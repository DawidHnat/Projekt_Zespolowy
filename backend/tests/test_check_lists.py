"""CHECK lists extended by parallel branches always match the models after upgrade."""

import os
import subprocess
import sys

import pytest
from sqlalchemy import create_engine
from sqlalchemy.engine import make_url

from app.core.check_lists import current_check_values
from app.modules.audit.models import ENTITY_TYPES
from app.modules.fleet.documents import ALL_ATTACHMENT_KINDS
from app.modules.preferences.router import MODULES


def test_postgres_check_lists_contain_every_branch_value():
    url = os.environ.get("TEST_DATABASE_URL")
    if not url:
        pytest.skip("Requires an isolated PostgreSQL database")
    parsed = make_url(url)
    assert parsed.host in ("127.0.0.1", "localhost")
    assert parsed.database.startswith("fleet_flow_test")
    upgrade = subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        env={**os.environ, "DATABASE_URL": url, "SYNC_ENABLED": "false"},
        capture_output=True,
        text=True,
    )
    assert upgrade.returncode == 0, upgrade.stderr
    engine = create_engine(url)
    try:
        with engine.connect() as connection:
            checks = {
                ("audit_events", "ck_audit_events_entity_type"): set(ENTITY_TYPES),
                ("account_preferences", "ck_account_preferences_module"): set(MODULES),
                ("vehicle_attachments", "ck_vehicle_attachments_kind"): set(ALL_ATTACHMENT_KINDS),
            }
            for (table, name), expected in checks.items():
                assert set(current_check_values(connection, table, name) or ()) == expected, name
    finally:
        engine.dispose()
