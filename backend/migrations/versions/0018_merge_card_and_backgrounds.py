"""Join the vehicle card and account background migration branches."""

revision = "0018_merge_card_and_backgrounds"
down_revision = ("0017_merge_full_card_and_history", "0012_account_background_images")
branch_labels = None
depends_on = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
