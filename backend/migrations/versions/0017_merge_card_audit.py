"""Join the full vehicle card and append-only audit migrations (SCRUM-68)."""

revision = "0017_merge_card_audit"
down_revision = ("0016_vehicle_full_card", "0016_audit_events")


def upgrade():
    pass


def downgrade():
    pass
