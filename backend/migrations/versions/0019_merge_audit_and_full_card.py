"""Merge SCRUM-87 audit_events migration with SCRUM-68/70 full card & trips head."""

revision = "0019_merge_audit_and_full_card"
down_revision = ("0016_audit_events", "0018_merge_full_card_and_trips")
branch_labels = None
depends_on = None


def upgrade():
    pass


def downgrade():
    pass
