"""Join SCRUM-69 deadline cases with the fuel registry, driver photos and trip imports.

The fuel registry migration writes a fixed module list; if it ran after
0023_deadline_cases it dropped 'alerts'. Re-add the modules of both branches to the
current list (order-independent).
"""

from app.core.check_lists import change_check_values

revision = "0026_merge_deadline_cases"
down_revision = ("0025_merge_trip_file_fuel_photos", "0023_deadline_cases")
branch_labels = None
depends_on = None


def upgrade() -> None:
    change_check_values(
        "account_preferences",
        "ck_account_preferences_module",
        "module",
        add=("fuel-cards", "alerts"),
        fallback=("dashboard", "vehicles"),
    )


def downgrade() -> None:
    # Both parents stay applied after this step, so their modules remain valid.
    pass
