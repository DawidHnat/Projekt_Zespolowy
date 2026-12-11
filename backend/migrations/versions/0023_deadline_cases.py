"""SCRUM-69: shared deadline cases (inspection/insurance) and private read receipts."""

import sqlalchemy as sa
from alembic import op

revision = "0023_deadline_cases"
down_revision = "0022_merge_trip_dict_oil_email"
branch_labels = None
depends_on = None

ENTITY_TYPES_BEFORE = (
    "entity_type IN ('vehicle', 'vehicle_odometer', 'vehicle_document', "
    "'driver', 'driver_assignment', 'trip_annotation', 'user_account', 'user_session')"
)
ENTITY_TYPES_AFTER = (
    "entity_type IN ('vehicle', 'vehicle_odometer', 'vehicle_document', "
    "'driver', 'driver_assignment', 'trip_annotation', 'user_account', 'user_session', "
    "'deadline_case')"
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
    # The append-only audit log accepts the new entity; existing rows are unchanged.
    op.drop_constraint("ck_audit_events_entity_type", "audit_events", type_="check")
    op.create_check_constraint("ck_audit_events_entity_type", "audit_events", ENTITY_TYPES_AFTER)
    # Personal tiles of the alert centre are an account preference module. 'fuel-cards'
    # is allowed too: on a database that already has the fuel registry (its migration on
    # a parallel branch), existing rows of that module must keep passing the check.
    op.drop_constraint("ck_account_preferences_module", "account_preferences", type_="check")
    op.create_check_constraint(
        "ck_account_preferences_module",
        "account_preferences",
        "module IN ('dashboard', 'vehicles', 'fuel-cards', 'alerts')",
    )


def downgrade() -> None:
    op.execute("DELETE FROM account_preferences WHERE module = 'alerts'")
    op.drop_constraint("ck_account_preferences_module", "account_preferences", type_="check")
    op.create_check_constraint(
        "ck_account_preferences_module",
        "account_preferences",
        "module IN ('dashboard', 'vehicles', 'fuel-cards')",
    )
    op.drop_constraint("ck_audit_events_entity_type", "audit_events", type_="check")
    # Audit rows are append-only, so earlier deadline_case events stay; the old rule then
    # applies to new rows only.
    op.create_check_constraint(
        "ck_audit_events_entity_type",
        "audit_events",
        ENTITY_TYPES_BEFORE,
        postgresql_not_valid=True,
    )
    op.drop_table("deadline_case_receipts")
    op.drop_index("ix_deadline_cases_source_state", table_name="deadline_cases")
    op.drop_index("ix_deadline_cases_vehicle_id", table_name="deadline_cases")
    op.drop_table("deadline_cases")
