"""SCRUM-69: shared deadline cases (inspection/insurance) and private read receipts."""

import sqlalchemy as sa
from alembic import op

from app.core.check_lists import change_check_values

revision = "0023_deadline_cases"
down_revision = "0022_merge_trip_dict_oil_email"
branch_labels = None
depends_on = None

ENTITY_TYPES_BEFORE = (
    "vehicle",
    "vehicle_odometer",
    "vehicle_document",
    "driver",
    "driver_assignment",
    "trip_annotation",
    "user_account",
    "user_session",
)


def upgrade() -> None:
    op.create_table(
        "deadline_cases",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("source_account", sa.String(length=64), nullable=False),
        sa.Column("vehicle_id", sa.Uuid(), nullable=False),
        sa.Column("kind", sa.String(length=20), nullable=False),
        sa.Column("due_on", sa.Date(), nullable=False),
        sa.Column("state", sa.String(length=10), nullable=False),
        sa.Column("reason", sa.String(length=500), nullable=True),
        sa.Column("resolution", sa.String(length=20), nullable=True),
        sa.Column("new_due_on", sa.Date(), nullable=True),
        sa.Column("notified_severity", sa.String(length=10), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_by", sa.Uuid(), nullable=True),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.CheckConstraint("kind IN ('inspection', 'insurance')", name="ck_deadline_cases_kind"),
        sa.CheckConstraint(
            "state IN ('open', 'todo', 'done', 'closed')", name="ck_deadline_cases_state"
        ),
        sa.CheckConstraint(
            "resolution IS NULL OR resolution IN ('date_changed', 'handled')",
            name="ck_deadline_cases_resolution",
        ),
        sa.CheckConstraint("version >= 1", name="ck_deadline_cases_version"),
        sa.ForeignKeyConstraint(["vehicle_id"], ["vehicles.id"]),
        sa.ForeignKeyConstraint(["updated_by"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("vehicle_id", "kind", "due_on", name="uq_deadline_cases_cycle"),
    )
    op.create_index("ix_deadline_cases_vehicle_id", "deadline_cases", ["vehicle_id"])
    op.create_index("ix_deadline_cases_source_state", "deadline_cases", ["source_account", "state"])
    op.create_table(
        "deadline_case_receipts",
        sa.Column("case_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("read_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["case_id"], ["deadline_cases.id"]),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("case_id", "user_id"),
    )
    # Parallel branches extend the same CHECKs (SCRUM-92 audit type, SCRUM-43 module):
    # add only this branch's value to whatever the database already allows.
    change_check_values(
        "audit_events",
        "ck_audit_events_entity_type",
        "entity_type",
        add=("deadline_case",),
        fallback=ENTITY_TYPES_BEFORE,
    )
    change_check_values(
        "account_preferences",
        "ck_account_preferences_module",
        "module",
        add=("alerts",),
        fallback=("dashboard", "vehicles"),
    )


def downgrade() -> None:
    op.execute("DELETE FROM account_preferences WHERE module = 'alerts'")
    change_check_values(
        "account_preferences", "ck_account_preferences_module", "module", remove=("alerts",)
    )
    # Audit rows are append-only, so earlier deadline_case events stay; the narrower rule
    # then applies to new rows only.
    change_check_values(
        "audit_events",
        "ck_audit_events_entity_type",
        "entity_type",
        remove=("deadline_case",),
        not_valid=True,
    )
    op.drop_table("deadline_case_receipts")
    op.drop_index("ix_deadline_cases_source_state", table_name="deadline_cases")
    op.drop_index("ix_deadline_cases_vehicle_id", table_name="deadline_cases")
    op.drop_table("deadline_cases")
