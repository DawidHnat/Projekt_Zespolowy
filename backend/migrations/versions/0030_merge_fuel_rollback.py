"""Join fuel purchases and rollback ownership without changing application data."""

revision = "0030_merge_fuel_rollback"
down_revision = ("0029_merge_fuel_maintenance", "0029_merge_rollback_ownership")
branch_labels = None
depends_on = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
