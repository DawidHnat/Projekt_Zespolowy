"""Join the SCRUM-71/72 mileage log with the SCRUM-69 deadline cases (one Alembic head)."""

revision = "0027_merge_ledger_deadlines"
down_revision = ("0026_merge_deadline_cases", "0026_merge_trip_ledger")
branch_labels = None
depends_on = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
