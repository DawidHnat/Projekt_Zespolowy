"""Merge alert email outbox branch with audit and full vehicle card head."""

revision = "0020_merge_email_alerts_and_audit"
down_revision = ("0018_merge_email_vehicle_stack", "0019_merge_audit_and_full_card")
branch_labels = None
depends_on = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
