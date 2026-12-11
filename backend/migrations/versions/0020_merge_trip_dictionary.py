"""Merge the trip dictionary, audit events and full vehicle card."""

revision = "0020_merge_trip_dictionary"
down_revision = ("0018_merge_dictionary_stack", "0019_merge_audit_and_full_card")


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
