"""Join fuel purchases and the monthly mileage ledger under one Alembic head."""

revision = "0028_merge_fuel_ledger"
down_revision = ("0027_fuel_purchases", "0027_merge_ledger_deadlines")
branch_labels = None
depends_on = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
