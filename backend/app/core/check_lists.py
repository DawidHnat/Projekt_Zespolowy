"""Order-independent changes of `column IN (...)` CHECK constraints in migrations.

Parallel branches add their own value to the same CHECK (audit entity types,
preference modules, attachment kinds). Writing a fixed list would drop the value of
whichever branch ran first, so each migration reads the current definition from
PostgreSQL and adds or removes only its own value.
"""

import re

import sqlalchemy as sa
from alembic import op


def current_check_values(bind, table: str, name: str) -> list[str] | None:
    if bind.dialect.name != "postgresql":
        return None
    definition = bind.execute(
        sa.text(
            "SELECT pg_get_constraintdef(c.oid) FROM pg_constraint c "
            "JOIN pg_class t ON t.oid = c.conrelid WHERE t.relname = :table AND c.conname = :name"
        ),
        {"table": table, "name": name},
    ).scalar()
    return None if definition is None else re.findall(r"'([^']*)'", definition)


def change_check_values(
    table: str,
    name: str,
    column: str,
    *,
    add: tuple[str, ...] = (),
    remove: tuple[str, ...] = (),
    fallback: tuple[str, ...] = (),
    not_valid: bool = False,
) -> None:
    """Recreate the CHECK with the current values plus `add` minus `remove`."""
    current = current_check_values(op.get_bind(), table, name)
    values = list(current if current is not None else fallback)
    values += [value for value in add if value not in values]
    values = [value for value in values if value not in remove]
    listed = ", ".join("'" + value.replace("'", "''") + "'" for value in values)
    op.drop_constraint(name, table, type_="check")
    op.create_check_constraint(
        name, table, f"{column} IN ({listed})", postgresql_not_valid=not_valid
    )
