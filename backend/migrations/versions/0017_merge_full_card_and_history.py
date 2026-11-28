"""Join the full vehicle card with the account and trip history migrations."""

revision = "0017_merge_full_card_and_history"
down_revision = ("0016_vehicle_full_card", "0015_merge_accounts_and_trips")
branch_labels = None
depends_on = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
