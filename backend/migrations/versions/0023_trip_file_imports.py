"""Track XLSX trip import receipts without changing existing trip/annotation ownership."""

import sqlalchemy as sa
from alembic import op

revision = "0023_trip_file_imports"
down_revision = "0022_merge_trip_dict_oil_email"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "trip_file_imports",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("source_account", sa.String(64), nullable=False),
        sa.Column("content_hash", sa.String(64), nullable=False),
        sa.Column("report_year", sa.Integer(), nullable=False),
        sa.Column("created_by", sa.Uuid(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("first_day", sa.Date(), nullable=False),
        sa.Column("last_day", sa.Date(), nullable=False),
        sa.Column("summary", sa.JSON(), nullable=False),
        sa.UniqueConstraint("source_account", "content_hash", name="uq_trip_file_import_content"),
        sa.CheckConstraint("report_year = 2026", name="ck_trip_file_import_year"),
    )
    op.create_index("ix_trip_file_imports_source_account", "trip_file_imports", ["source_account"])
    op.create_table(
        "trip_file_entries",
        sa.Column(
            "trip_id", sa.Uuid(), sa.ForeignKey("trips.id", ondelete="CASCADE"), primary_key=True
        ),
        sa.Column("import_id", sa.Uuid(), sa.ForeignKey("trip_file_imports.id"), nullable=False),
        sa.Column("natural_key", sa.String(64), nullable=False, unique=True),
        sa.Column("source_hash", sa.String(64), nullable=False),
        sa.Column("source_values", sa.JSON(), nullable=False),
        sa.Column("issues", sa.JSON(), nullable=False),
    )
    op.create_index("ix_trip_file_entries_import_id", "trip_file_entries", ["import_id"])


def downgrade():
    # Trips and their annotations are retained. The rollback runbook requires
    # pausing history refresh until provenance-aware code is restored.
    op.drop_table("trip_file_entries")
    op.drop_table("trip_file_imports")
