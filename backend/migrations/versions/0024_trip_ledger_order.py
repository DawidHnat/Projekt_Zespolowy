"""SCRUM-72: persistent order of the mileage log per vehicle and month, known start time."""

import sqlalchemy as sa
from alembic import op

revision = "0024_trip_ledger_order"
down_revision = "0023_trip_ledger"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "trip_ledger_orders",
        sa.Column("vehicle_id", sa.Uuid(), nullable=False),
        sa.Column("month", sa.String(length=7), nullable=False),
        sa.Column("trip_ids", sa.JSON(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("updated_by", sa.Uuid(), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("version >= 1", name="ck_trip_ledger_orders_version"),
        sa.ForeignKeyConstraint(["vehicle_id"], ["vehicles.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["updated_by"], ["users.id"]),
        sa.PrimaryKeyConstraint("vehicle_id", "month"),
    )
    op.add_column(
        "trips",
        sa.Column("start_time_known", sa.Boolean(), nullable=False, server_default=sa.true()),
    )


def downgrade() -> None:
    # A saved order or a manual entry without its start time would be lost: refuse.
    connection = op.get_bind()
    if connection.dialect.name == "postgresql":
        connection.execute(sa.text("LOCK TABLE trips, trip_ledger_orders IN ACCESS EXCLUSIVE MODE"))
    orders = connection.scalar(sa.text("SELECT count(*) FROM trip_ledger_orders"))
    untimed = connection.scalar(sa.text("SELECT count(*) FROM trips WHERE NOT start_time_known"))
    if orders or untimed:
        raise RuntimeError(
            "SCRUM-72: a saved mileage log order or an entry without its start time exists and "
            "cannot be represented by the old schema; keep the schema and roll back the application"
        )
    op.drop_column("trips", "start_time_known")
    op.drop_table("trip_ledger_orders")
