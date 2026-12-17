"""Protect manual vehicle card edits written by pre-0011 backends during rollback (SCRUM-169).

When an older backend (e.g. dff6240) runs on an expanded schema (0011+), its PATCH
updates ``vehicles.name`` / ``license_plate`` / ``vehicle_type`` (without incrementing
``card_version`` or setting ``manual_*`` flags). The new backend explicitly signals
managed writes with transaction-local ``SET LOCAL fleet_flow.card_ownership_managed = 'true'``.
Any unmanaged UPDATE (legacy backend) that changes ``name``, ``license_plate``, or
``vehicle_type`` automatically marks the corresponding ``manual_*`` flag and
``locally_edited = TRUE``, while managed writes (sync or explicit reset to FALSE)
are never overridden by the trigger.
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
            IF COALESCE(
                current_setting('fleet_flow.card_ownership_managed', true),
                ''
            ) = 'true' THEN
                RETURN NEW;
            END IF;
            IF NEW.name IS DISTINCT FROM OLD.name THEN
                NEW.manual_name := TRUE;
                NEW.locally_edited := TRUE;
            END IF;
            IF NEW.license_plate IS DISTINCT FROM OLD.license_plate THEN
                NEW.manual_license_plate := TRUE;
                NEW.locally_edited := TRUE;
            END IF;
            IF NEW.vehicle_type IS DISTINCT FROM OLD.vehicle_type THEN
                NEW.manual_vehicle_type := TRUE;
                NEW.locally_edited := TRUE;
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
