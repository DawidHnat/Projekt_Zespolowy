"""SCRUM-24: mark trips and stops that a later complete report no longer lists.

0012_trip_history is already on main, so the columns are added in a new revision.
"""

import sqlalchemy as sa
from alembic import op

revision = "0016_trip_withdrawn"
down_revision = "0012_account_background_images"
TABLES = ("trips", "trip_stops")


def upgrade():
    for table in TABLES:
        op.add_column(table, sa.Column("withdrawn_at", sa.DateTime(timezone=True)))


def downgrade():
    connection = op.get_bind()
    if connection.dialect.name == "postgresql":
        # Lock before checking so a concurrent import is either seen or waits.
        op.execute("LOCK TABLE trips, trip_stops IN ACCESS EXCLUSIVE MODE")
    # Without the mark a withdrawn record would silently become current again.
    if connection.scalar(
        sa.text(
            "SELECT (SELECT count(*) FROM trips WHERE withdrawn_at IS NOT NULL) "
            "+ (SELECT count(*) FROM trip_stops WHERE withdrawn_at IS NOT NULL)"
        )
    ):
        raise RuntimeError(
            "SCRUM-24: withdrawn trips or stops exist and cannot be represented by the "
            "previous schema; keep the schema and do not start an application without "
            "withdrawn_at support: it would count them (see backend/README.md)"
        )
    for table in reversed(TABLES):
        op.drop_column(table, "withdrawn_at")
