"""SCRUM-71: manual mileage entries, local corrections and exclusions."""

import sqlalchemy as sa
from alembic import op

revision = "0023_trip_ledger"
down_revision = "0022_merge_trip_dict_oil_email"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "trips",
        sa.Column("origin", sa.String(length=10), server_default="webfleet", nullable=False),
    )
    op.create_check_constraint("ck_trips_origin", "trips", "origin IN ('webfleet', 'manual')")
    op.add_column("trip_annotations", sa.Column("start_label", sa.String(length=500)))
    op.add_column("trip_annotations", sa.Column("end_label", sa.String(length=500)))
    op.add_column("trip_annotations", sa.Column("distance_km", sa.Numeric(14, 3)))
    op.add_column("trip_annotations", sa.Column("excluded_at", sa.DateTime(timezone=True)))
    op.add_column("trip_annotations", sa.Column("excluded_by", sa.Uuid()))
    op.add_column("trip_annotations", sa.Column("excluded_reason", sa.String(length=500)))
    op.create_foreign_key(
        "trip_annotations_excluded_by_fkey", "trip_annotations", "users", ["excluded_by"], ["id"]
    )
    op.create_check_constraint(
        "ck_trip_annotations_distance",
        "trip_annotations",
        "distance_km IS NULL OR (distance_km >= 0 AND distance_km <= 99999999999.999)",
    )


def downgrade() -> None:
    # Manual entries, corrections and exclusions cannot be represented by the old schema:
    # refuse instead of deleting them (same rule as SCRUM-58).
    connection = op.get_bind()
    if connection.dialect.name == "postgresql":
        connection.execute(sa.text("LOCK TABLE trips, trip_annotations IN ACCESS EXCLUSIVE MODE"))
    manual = connection.scalar(sa.text("SELECT count(*) FROM trips WHERE origin = 'manual'"))
    local = connection.scalar(
        sa.text(
            "SELECT count(*) FROM trip_annotations WHERE start_label IS NOT NULL "
            "OR end_label IS NOT NULL OR distance_km IS NOT NULL OR excluded_at IS NOT NULL"
        )
    )
    if manual or local:
        raise RuntimeError(
            "SCRUM-71: manual mileage entries, corrections or exclusions exist and cannot be "
            "represented by the old schema; keep the schema and roll back the application"
        )
    op.drop_constraint("ck_trip_annotations_distance", "trip_annotations", type_="check")
    op.drop_constraint("trip_annotations_excluded_by_fkey", "trip_annotations", type_="foreignkey")
    for column in ("excluded_reason", "excluded_by", "excluded_at", "distance_km", "end_label"):
        op.drop_column("trip_annotations", column)
    op.drop_column("trip_annotations", "start_label")
    op.drop_constraint("ck_trips_origin", "trips", type_="check")
    op.drop_column("trips", "origin")
