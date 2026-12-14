"""Join the fuel purchase and maintenance histories without changing tables."""

revision = "0029_merge_fuel_maintenance"
down_revision = ("0028_merge_fuel_ledger", "0028_merge_maintenance_ledger")
branch_labels = None
depends_on = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
