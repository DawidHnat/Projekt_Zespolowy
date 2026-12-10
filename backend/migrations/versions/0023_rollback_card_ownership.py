"""Protect manual vehicle card edits written by pre-0011 backends during rollback (SCRUM-169).

When an older backend runs on an expanded schema (0011+), its PATCH updates
``vehicles.name`` / ``license_plate`` / ``vehicle_type`` and increments
``vehicles.card_version`` without setting ``manual_name`` / ``manual_license_plate`` /
``manual_vehicle_type``. This PostgreSQL BEFORE UPDATE trigger preserves field
ownership automatically so resuming sync on the newer backend never overwrites
those manual edits.
"""

from alembic import op

revision = "0023_rollback_card_ownership"
down_revision = "0022_merge_trip_dict_oil_email"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name != "postgresql":
        return
    op.execute(
        """
        CREATE OR REPLACE FUNCTION fleet_flow_preserve_rollback_card_ownership()
        RETURNS trigger
        LANGUAGE plpgsql
        AS $$
        BEGIN
            IF NEW.card_version > OLD.card_version THEN
                IF NEW.name IS DISTINCT FROM OLD.name
                   AND NEW.manual_name = OLD.manual_name THEN
                    NEW.manual_name := TRUE;
                END IF;
                IF NEW.license_plate IS DISTINCT FROM OLD.license_plate
                   AND NEW.manual_license_plate = OLD.manual_license_plate THEN
                    NEW.manual_license_plate := TRUE;
                END IF;
                IF NEW.vehicle_type IS DISTINCT FROM OLD.vehicle_type
                   AND NEW.manual_vehicle_type = OLD.manual_vehicle_type THEN
                    NEW.manual_vehicle_type := TRUE;
                END IF;
            END IF;
            RETURN NEW;
        END;
        $$;
        """
    )
    op.execute(
        """
        DROP TRIGGER IF EXISTS trg_vehicles_preserve_rollback_ownership ON vehicles;
        CREATE TRIGGER trg_vehicles_preserve_rollback_ownership
        BEFORE UPDATE ON vehicles
        FOR EACH ROW
        EXECUTE FUNCTION fleet_flow_preserve_rollback_card_ownership();
        """
    )


def downgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name != "postgresql":
        return
    op.execute("DROP TRIGGER IF EXISTS trg_vehicles_preserve_rollback_ownership ON vehicles;")
    op.execute("DROP FUNCTION IF EXISTS fleet_flow_preserve_rollback_card_ownership();")
