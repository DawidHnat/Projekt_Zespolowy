"""SCRUM-92: maintenance entries with costs, service documents and the oil change link."""

import sqlalchemy as sa
from alembic import op

revision = "0026_maintenance_entries"
down_revision = "0025_merge_trip_file_fuel_photos"
branch_labels = None
depends_on = None

ENTITY_TYPES_BEFORE = (
    "entity_type IN ('vehicle', 'vehicle_odometer', 'vehicle_document', "
    "'driver', 'driver_assignment', 'trip_annotation', 'user_account', 'user_session')"
)
ENTITY_TYPES_AFTER = (
    "entity_type IN ('vehicle', 'vehicle_odometer', 'vehicle_document', "
    "'driver', 'driver_assignment', 'trip_annotation', 'user_account', 'user_session', "
    "'maintenance_entry')"
)


def upgrade() -> None:
    op.create_table(
        "maintenance_entries",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("vehicle_id", sa.Uuid(), nullable=False),
        sa.Column("category", sa.String(length=10), nullable=False),
        sa.Column("performed_day", sa.Date(), nullable=False),
        sa.Column("odometer_km", sa.Numeric(14, 1), nullable=True),
        sa.Column("description", sa.String(length=2000), nullable=False),
        sa.Column("workshop", sa.String(length=200), nullable=True),
        sa.Column("amount", sa.Numeric(10, 2), nullable=True),
        sa.Column("currency", sa.String(length=3), nullable=True),
        sa.Column("oil_change_id", sa.Uuid(), nullable=True),
        sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("archived_by", sa.Uuid(), nullable=True),
        sa.Column("archived_reason", sa.String(length=500), nullable=True),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("created_by", sa.Uuid(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_by", sa.Uuid(), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "category IN ('repair', 'tyres', 'other', 'oil')", name="ck_maintenance_category"
        ),
        sa.CheckConstraint(
            "odometer_km IS NULL OR odometer_km >= 0", name="ck_maintenance_odometer"
        ),
        sa.CheckConstraint(
            "amount IS NULL OR (amount >= 0 AND amount <= 99999999.99)",
            name="ck_maintenance_amount",
        ),
        sa.CheckConstraint(
            "(amount IS NULL) = (currency IS NULL)", name="ck_maintenance_amount_currency"
        ),
        sa.CheckConstraint(
            "(category = 'oil') = (oil_change_id IS NOT NULL)", name="ck_maintenance_oil_link"
        ),
        sa.CheckConstraint("version >= 1", name="ck_maintenance_version"),
        sa.ForeignKeyConstraint(["vehicle_id"], ["vehicles.id"]),
        sa.ForeignKeyConstraint(["oil_change_id"], ["oil_changes.id"]),
        sa.ForeignKeyConstraint(["archived_by"], ["users.id"]),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"]),
        sa.ForeignKeyConstraint(["updated_by"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("oil_change_id", name="uq_maintenance_oil_change"),
    )
    op.create_index("ix_maintenance_entries_vehicle_id", "maintenance_entries", ["vehicle_id"])
    # Every oil change recorded so far gets its single linked entry (no cost yet).
    op.execute(
        "INSERT INTO maintenance_entries (id, vehicle_id, category, performed_day, odometer_km, "
        "description, oil_change_id, version, created_by, created_at, updated_by, updated_at) "
        "SELECT id, vehicle_id, 'oil', performed_day, odometer_km, 'Wymiana oleju', id, 1, "
        "author_id, recorded_at, author_id, recorded_at FROM oil_changes"
    )
    op.add_column(
        "vehicle_attachments", sa.Column("maintenance_entry_id", sa.Uuid(), nullable=True)
    )
    op.create_foreign_key(
        "vehicle_attachments_maintenance_entry_id_fkey",
        "vehicle_attachments",
        "maintenance_entries",
        ["maintenance_entry_id"],
        ["id"],
    )
    op.create_index(
        "ix_vehicle_attachments_maintenance_entry_id",
        "vehicle_attachments",
        ["maintenance_entry_id"],
    )
    op.drop_constraint("ck_vehicle_attachments_kind", "vehicle_attachments", type_="check")
    op.create_check_constraint(
        "ck_vehicle_attachments_kind",
        "vehicle_attachments",
        "kind IN ('inspection', 'insurance', 'vehicle_photo', 'service_document')",
    )
    op.drop_constraint("ck_audit_events_entity_type", "audit_events", type_="check")
    op.create_check_constraint("ck_audit_events_entity_type", "audit_events", ENTITY_TYPES_AFTER)


def downgrade() -> None:
    # Local maintenance data cannot be represented by the old schema: refuse instead of
    # silently deleting entries, costs or document metadata (same rule as SCRUM-58).
    connection = op.get_bind()
    if connection.dialect.name == "postgresql":
        connection.execute(
            sa.text("LOCK TABLE maintenance_entries, vehicle_attachments IN ACCESS EXCLUSIVE MODE")
        )
    documents = connection.scalar(
        sa.text("SELECT count(*) FROM vehicle_attachments WHERE kind = 'service_document'")
    )
    # Oil entries that only mirror an oil change (no cost, workshop or archive) are derived
    # data and can be recreated by upgrading again.
    local = connection.scalar(
        sa.text(
            "SELECT count(*) FROM maintenance_entries WHERE category <> 'oil' "
            "OR amount IS NOT NULL OR workshop IS NOT NULL OR archived_at IS NOT NULL "
            "OR description <> 'Wymiana oleju' OR version > 1"
        )
    )
    if documents or local:
        raise RuntimeError(
            "SCRUM-92: maintenance entries, costs or service documents exist and cannot be "
            "represented by the old schema; keep the schema and roll back the application"
        )
    op.drop_constraint("ck_vehicle_attachments_kind", "vehicle_attachments", type_="check")
    op.create_check_constraint(
        "ck_vehicle_attachments_kind",
        "vehicle_attachments",
        "kind IN ('inspection', 'insurance', 'vehicle_photo')",
    )
    op.drop_index("ix_vehicle_attachments_maintenance_entry_id", "vehicle_attachments")
    op.drop_constraint(
        "vehicle_attachments_maintenance_entry_id_fkey", "vehicle_attachments", type_="foreignkey"
    )
    op.drop_column("vehicle_attachments", "maintenance_entry_id")
    op.drop_index("ix_maintenance_entries_vehicle_id", "maintenance_entries")
    op.drop_table("maintenance_entries")
    op.drop_constraint("ck_audit_events_entity_type", "audit_events", type_="check")
    # Audit rows are append-only; earlier maintenance events stay, new rows follow the old rule.
    op.create_check_constraint(
        "ck_audit_events_entity_type",
        "audit_events",
        ENTITY_TYPES_BEFORE,
        postgresql_not_valid=True,
    )
