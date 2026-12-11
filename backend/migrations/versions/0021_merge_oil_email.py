"""Merge the oil service and alert email heads without changing data."""

revision = "0021_merge_oil_email"
down_revision = ("0020_merge_oil_audit_full_card", "0020_merge_email_alerts_audit")
branch_labels = None
depends_on = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
