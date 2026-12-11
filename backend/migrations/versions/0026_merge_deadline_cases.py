"""Join SCRUM-69 deadline cases with the fuel registry, driver photos and trip imports.

Both parents rewrite ck_account_preferences_module; whichever ran last kept only its
own module. The joined schema allows every module of both branches.
"""

from alembic import op

revision = "0026_merge_deadline_cases"
down_revision = ("0025_merge_trip_file_fuel_photos", "0023_deadline_cases")
branch_labels = None
depends_on = None

ALL_MODULES = "module IN ('dashboard', 'vehicles', 'fuel-cards', 'alerts')"


def upgrade() -> None:
    with op.batch_alter_table("account_preferences") as batch:
        batch.drop_constraint("ck_account_preferences_module", type_="check")
        batch.create_check_constraint("ck_account_preferences_module", ALL_MODULES)


def downgrade() -> None:
    # Both parents stay applied after this step, so all four modules remain valid.
    pass
