"""Private driver photos, separate from account preferences."""

import sqlalchemy as sa
from alembic import op

revision = "0023_driver_photos"
down_revision = "0022_merge_trip_dict_oil_email"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "drivers", sa.Column("photo_version", sa.Integer(), nullable=False, server_default="0")
    )
    op.create_table(
        "driver_photos",
        sa.Column(
            "driver_id",
            sa.Uuid(),
            sa.ForeignKey("drivers.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("content", sa.LargeBinary(), nullable=False),
        sa.Column("mime_type", sa.String(50), nullable=False),
        sa.Column("uploaded_by", sa.Uuid(), sa.ForeignKey("users.id")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade():
    op.drop_table("driver_photos")
    op.drop_column("drivers", "photo_version")
