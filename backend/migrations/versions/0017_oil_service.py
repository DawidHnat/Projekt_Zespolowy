"""SCRUM-189: local oil intervals, append-only history and idempotent writes."""

import sqlalchemy as sa
from alembic import op

revision = "0017_oil_service"
down_revision = "0016_trip_withdrawn"


def upgrade():
    op.create_table(
        "oil_plans",
        sa.Column("vehicle_id", sa.Uuid(), sa.ForeignKey("vehicles.id"), primary_key=True),
        sa.Column("interval_km", sa.Numeric(14, 1), nullable=False),
        sa.Column("interval_days", sa.Integer(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("last_day", sa.Date()),
        sa.Column("last_odometer_km", sa.Numeric(14, 1)),
        sa.CheckConstraint("interval_km > 0 AND interval_days > 0 AND interval_days <= 36500"),
        sa.CheckConstraint("version >= 1"),
    )
    op.create_table(
        "oil_changes",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("vehicle_id", sa.Uuid(), sa.ForeignKey("vehicles.id"), nullable=False),
        sa.Column("performed_day", sa.Date(), nullable=False),
        sa.Column("odometer_km", sa.Numeric(14, 1), nullable=False),
        sa.Column("scope", sa.String(10), nullable=False),
        sa.Column("author_id", sa.Uuid(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("recorded_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("vehicle_id", "performed_day"),
        sa.CheckConstraint("odometer_km >= 0"),
        sa.CheckConstraint("scope = 'oil'"),
    )
    op.create_index("ix_oil_changes_vehicle_id", "oil_changes", ["vehicle_id"])
    op.create_table(
        "oil_mutations",
        sa.Column("vehicle_id", sa.Uuid(), sa.ForeignKey("vehicles.id"), primary_key=True),
        sa.Column("request_id", sa.Uuid(), primary_key=True),
        sa.Column("fingerprint", sa.String(64), nullable=False),
        sa.Column("result_version", sa.Integer(), nullable=False),
    )


def downgrade():
    connection = op.get_bind()
    if connection.dialect.name == "postgresql":
        op.execute("LOCK TABLE oil_plans, oil_changes, oil_mutations IN ACCESS EXCLUSIVE MODE")
    if any(
        connection.scalar(sa.text(f"SELECT count(*) FROM {table}"))
        for table in ("oil_plans", "oil_changes", "oil_mutations")
    ):
        raise RuntimeError(
            "SCRUM-189: oil service data exists; keep the additive schema or restore "
            "a verified backup, never discard service history"
        )
    op.drop_table("oil_mutations")
    op.drop_index("ix_oil_changes_vehicle_id", table_name="oil_changes")
    op.drop_table("oil_changes")
    op.drop_table("oil_plans")
