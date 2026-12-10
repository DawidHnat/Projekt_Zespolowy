"""Add trip dictionary table for named places and trip purposes (SCRUM-90)."""

import sqlalchemy as sa
from alembic import op

revision = "0017_trip_dictionary"
down_revision = "0016_trip_withdrawn"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "trip_dictionary_entries",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("source_account", sa.String(length=64), nullable=False),
        sa.Column("kind", sa.String(length=16), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("normalized_name", sa.String(length=200), nullable=False),
        sa.Column("address", sa.String(length=500), nullable=True),
        sa.Column("archived", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_by", sa.Uuid(), sa.ForeignKey("users.id"), nullable=False),
        sa.UniqueConstraint(
            "source_account",
            "kind",
            "normalized_name",
            name="uq_trip_dict_account_kind_name",
        ),
        sa.CheckConstraint("kind IN ('place', 'purpose')", name="ck_trip_dict_kind"),
        sa.CheckConstraint("version >= 1", name="ck_trip_dict_version"),
    )
    op.create_index(
        "ix_trip_dict_account_kind_archived",
        "trip_dictionary_entries",
        ["source_account", "kind", "archived"],
    )


def downgrade() -> None:
    op.drop_index("ix_trip_dict_account_kind_archived", table_name="trip_dictionary_entries")
    op.drop_table("trip_dictionary_entries")
