"""Join SCRUM-92 maintenance entries with the SCRUM-71/72 mileage log (one Alembic head)."""

revision = "0028_merge_maintenance_ledger"
down_revision = ("0027_merge_ledger_deadlines", "0027_merge_maintenance_deadlines")
branch_labels = None
depends_on = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
