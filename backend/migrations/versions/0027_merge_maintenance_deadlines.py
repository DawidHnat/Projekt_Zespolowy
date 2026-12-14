"""Join SCRUM-92 maintenance entries with the SCRUM-69 deadline cases (one Alembic head).

Both add their own audit entity type through app.core.check_lists, so the joined
schema already allows deadline_case and maintenance_entry whatever ran first.
"""

revision = "0027_merge_maintenance_deadlines"
down_revision = ("0026_merge_deadline_cases", "0026_maintenance_entries")
branch_labels = None
depends_on = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
