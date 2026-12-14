"""Merge SCRUM-169 rollback ownership trigger head with current main head."""

revision = "0029_merge_rollback_ownership"
down_revision = ("0028_merge_maintenance_ledger", "0023_rollback_card_ownership")
branch_labels = None
depends_on = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
