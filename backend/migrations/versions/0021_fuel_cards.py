"""SCRUM-192: fuel registry, assignment history, encrypted PIN and private layouts."""

import sqlalchemy as sa
from alembic import op

revision = "0021_fuel_cards"
down_revision = "0020_merge_oil_audit_full_card"


def upgrade():
    op.create_table(
        "fuel_cards",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("source_account", sa.String(64), nullable=False),
        sa.Column("identifier", sa.String(100), nullable=False),
        sa.Column("identifier_key", sa.String(300), nullable=False),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("operator", sa.String(80), nullable=False),
        sa.Column("operator_key", sa.String(240), nullable=False),
        sa.Column("last_four", sa.String(4)),
        sa.Column("status", sa.String(10), nullable=False),
        sa.Column("kind", sa.String(10), nullable=False),
        sa.Column("expires_on", sa.Date()),
        sa.Column("vehicle_id", sa.Uuid(), sa.ForeignKey("vehicles.id")),
        sa.Column("archived", sa.Boolean(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("search_text", sa.Text(), nullable=False),
        sa.Column("pin_ciphertext", sa.Text()),
        sa.UniqueConstraint("source_account", "identifier_key", name="uq_fuel_card_identifier"),
        sa.CheckConstraint("version >= 1"),
        sa.CheckConstraint("kind IN ('vehicle','canister','other')"),
        sa.CheckConstraint("status IN ('active','inactive','blocked')"),
        sa.CheckConstraint("kind = 'vehicle' OR vehicle_id IS NULL"),
        sa.CheckConstraint("last_four IS NULL OR length(last_four) = 4"),
    )
    op.create_index("ix_fuel_cards_source_account", "fuel_cards", ["source_account"])
    op.create_table(
        "fuel_card_assignments",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("card_id", sa.Uuid(), sa.ForeignKey("fuel_cards.id"), nullable=False),
        sa.Column("vehicle_id", sa.Uuid(), sa.ForeignKey("vehicles.id"), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ended_at", sa.DateTime(timezone=True)),
        sa.Column("started_by", sa.Uuid(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("ended_by", sa.Uuid(), sa.ForeignKey("users.id")),
    )
    op.create_index("ix_fuel_card_assignments_card_id", "fuel_card_assignments", ["card_id"])
    op.create_index(
        "uq_fuel_card_open_assignment",
        "fuel_card_assignments",
        ["card_id"],
        unique=True,
        postgresql_where=sa.text("ended_at IS NULL"),
        sqlite_where=sa.text("ended_at IS NULL"),
    )
    op.create_table(
        "fuel_card_audit",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("card_id", sa.Uuid(), sa.ForeignKey("fuel_cards.id"), nullable=False),
        sa.Column("actor_id", sa.Uuid(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("action", sa.String(32), nullable=False),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_fuel_card_audit_card_id", "fuel_card_audit", ["card_id"])
    op.create_table(
        "fuel_card_mutations",
        sa.Column("card_id", sa.Uuid(), sa.ForeignKey("fuel_cards.id"), primary_key=True),
        sa.Column("request_id", sa.Uuid(), primary_key=True),
        sa.Column("fingerprint", sa.String(64), nullable=False),
        sa.Column("result_version", sa.Integer(), nullable=False),
    )
    with op.batch_alter_table("account_preferences") as batch:
        batch.drop_constraint("ck_account_preferences_module", type_="check")
        batch.create_check_constraint(
            "ck_account_preferences_module", "module IN ('dashboard','vehicles','fuel-cards')"
        )


def downgrade():
    connection = op.get_bind()
    if connection.dialect.name == "postgresql":
        op.execute(
            "LOCK TABLE fuel_cards, fuel_card_assignments, fuel_card_audit, "
            "fuel_card_mutations, account_preferences IN ACCESS EXCLUSIVE MODE"
        )
    occupied = connection.scalar(sa.text("SELECT count(*) FROM fuel_cards"))
    preferences = connection.scalar(
        sa.text("SELECT count(*) FROM account_preferences WHERE module='fuel-cards'")
    )
    if occupied or preferences:
        raise RuntimeError(
            "SCRUM-192: fuel registry or layout exists; keep the additive schema, "
            "never discard card history or encrypted PIN"
        )
    with op.batch_alter_table("account_preferences") as batch:
        batch.drop_constraint("ck_account_preferences_module", type_="check")
        batch.create_check_constraint(
            "ck_account_preferences_module", "module IN ('dashboard','vehicles')"
        )
    op.drop_table("fuel_card_mutations")
    op.drop_index("ix_fuel_card_audit_card_id", table_name="fuel_card_audit")
    op.drop_table("fuel_card_audit")
    op.drop_index("uq_fuel_card_open_assignment", table_name="fuel_card_assignments")
    op.drop_index("ix_fuel_card_assignments_card_id", table_name="fuel_card_assignments")
    op.drop_table("fuel_card_assignments")
    op.drop_index("ix_fuel_cards_source_account", table_name="fuel_cards")
    op.drop_table("fuel_cards")
