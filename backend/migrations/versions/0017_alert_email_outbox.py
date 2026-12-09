"""Add alert email subscriptions and persistent outbox tables (SCRUM-73)."""

import sqlalchemy as sa
from alembic import op

revision = "0017_alert_email_outbox"
down_revision = "0016_trip_withdrawn"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "alert_email_subscriptions",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("source_account", sa.String(length=64), nullable=False),
        sa.Column("recipient_email", sa.String(length=254), nullable=False),
        sa.Column("normalized_email", sa.String(length=254), nullable=False),
        sa.Column("alert_types", sa.String(length=200), nullable=False),
        sa.Column("severities", sa.String(length=100), nullable=False),
        sa.Column("frequency", sa.String(length=32), nullable=False),
        sa.Column("active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_by", sa.Uuid(), sa.ForeignKey("users.id"), nullable=False),
        sa.UniqueConstraint(
            "source_account", "normalized_email", name="uq_alert_email_sub_account_email"
        ),
        sa.CheckConstraint(
            "frequency IN ('immediate_urgent', 'daily_digest')",
            name="ck_alert_email_sub_frequency",
        ),
        sa.CheckConstraint("version >= 1", name="ck_alert_email_sub_version"),
    )
    op.create_table(
        "alert_email_outbox",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("source_account", sa.String(length=64), nullable=False),
        sa.Column(
            "subscription_id",
            sa.Uuid(),
            sa.ForeignKey("alert_email_subscriptions.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("alert_id", sa.Uuid(), nullable=True),
        sa.Column("recipient_email", sa.String(length=254), nullable=False),
        sa.Column("alert_type", sa.String(length=40), nullable=False),
        sa.Column("severity", sa.String(length=20), nullable=False),
        sa.Column("period_key", sa.String(length=40), nullable=False),
        sa.Column("dedup_key", sa.String(length=64), nullable=False),
        sa.Column("subject", sa.String(length=200), nullable=False),
        sa.Column("body_text", sa.Text(), nullable=False),
        sa.Column("body_html", sa.Text(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="pending"),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("max_attempts", sa.Integer(), nullable=False, server_default="3"),
        sa.Column("next_attempt_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("sent_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("diagnostic_code", sa.String(length=80), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("dedup_key", name="uq_alert_email_outbox_dedup"),
        sa.CheckConstraint(
            "status IN ('pending', 'sent', 'failed', 'cancelled', 'uncertain')",
            name="ck_alert_email_outbox_status",
        ),
    )
    op.create_index(
        "ix_alert_email_outbox_status_next", "alert_email_outbox", ["status", "next_attempt_at"]
    )
    op.create_index(
        "ix_alert_email_outbox_alert_status", "alert_email_outbox", ["alert_id", "status"]
    )


def downgrade() -> None:
    op.drop_index("ix_alert_email_outbox_alert_status", table_name="alert_email_outbox")
    op.drop_index("ix_alert_email_outbox_status_next", table_name="alert_email_outbox")
    op.drop_table("alert_email_outbox")
    op.drop_table("alert_email_subscriptions")
