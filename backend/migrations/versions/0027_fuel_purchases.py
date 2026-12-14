"""Persist reviewed fuel purchases separately from the card registry."""

import sqlalchemy as sa
from alembic import op

revision = "0027_fuel_purchases"
down_revision = "0026_merge_deadline_cases"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "fuel_purchases",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("source_account", sa.String(64), nullable=False),
        sa.Column("source_key", sa.String(64), nullable=False),
        sa.Column("source_file_hash", sa.String(64), nullable=False),
        sa.Column("source_row", sa.Integer(), nullable=False),
        sa.Column("card_id", sa.Uuid(), sa.ForeignKey("fuel_cards.id"), nullable=False),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("facts", sa.JSON(), nullable=False),
        sa.Column("imported_by", sa.Uuid(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("imported_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("source_account", "source_key", name="uq_fuel_purchase_source"),
    )
    for column in ("source_account", "card_id", "occurred_at"):
        op.create_index(f"ix_fuel_purchases_{column}", "fuel_purchases", [column])


def downgrade():
    op.drop_table("fuel_purchases")
