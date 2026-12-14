"""Private reviewed mapping; card purchase facts never infer historic vehicle assignment."""

import re
from collections import Counter
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import select, text

from app.core.models import Vehicle
from app.modules.auth.service import aware
from app.modules.fleet.sync import source_lock_id
from app.modules.fuel_cards.models import FuelCard, FuelPurchase
from app.modules.fuel_cards.purchase_parser import fingerprint
from app.modules.fuel_cards.service import audit


def plan(session, source, rows, mapping):
    cards = session.scalars(select(FuelCard).where(FuelCard.source_account == source)).all()
    by_id = {str(card.id): card for card in cards}
    vehicles = {
        str(v.id): v
        for v in session.scalars(select(Vehicle).where(Vehicle.source_account == source))
    }
    groups, actions, seen, conflicts = {}, [], {}, 0
    stored = {
        r.source_key: r
        for r in session.scalars(select(FuelPurchase).where(FuelPurchase.source_account == source))
    }
    if set(mapping) - {r["group"] for r in rows}:
        raise ValueError("UNKNOWN_MAPPING_GROUP")
    for row in rows:
        group = row["group"]
        if group not in groups:
            candidates = []
            for card in cards:
                v = vehicles.get(str(card.vehicle_id))
                plate = (
                    "".join(c for c in (v.license_plate or "") if c.isalnum()).casefold()
                    if v
                    else ""
                )
                if (
                    card.operator.upper() == row["facts"]["operator"]
                    and card.last_four == row["last_four"]
                    and plate
                    and plate == row["plate"]
                ):
                    candidates.append({"id": str(card.id), "name": card.name})
            chosen = by_id.get(mapping.get(group))
            if group in mapping and mapping[group] is not None and not chosen:
                raise ValueError("MAPPING_OUTSIDE_SOURCE")
            if chosen and (
                chosen.operator.upper() != row["facts"]["operator"]
                or chosen.last_four != row["last_four"]
            ):
                raise ValueError("MAPPING_CARD_MISMATCH")
            groups[group] = {
                "group": group,
                "operator": row["facts"]["operator"],
                "last_four": row["last_four"],
                "plate": row["plate"],
                "candidates": candidates,
                "card_id": str(chosen.id) if chosen else None,
                "card_version": chosen.version if chosen else None,
                "skipped": group in mapping and mapping[group] is None,
            }
        chosen = groups[group]["card_id"]
        facts_hash = fingerprint([row["occurred_at"].isoformat(), row["facts"]])
        if row["key"] in seen:
            conflicts += seen[row["key"]] != facts_hash
            continue
        seen[row["key"]] = facts_hash
        previous = stored.get(row["key"])
        if (
            previous
            and chosen
            and (
                previous.facts != row["facts"]
                or str(previous.card_id) != chosen
                or aware(previous.occurred_at) != row["occurred_at"]
            )
        ):
            conflicts += 1
        if chosen:
            actions.append((row, previous, chosen))
    unresolved = sum(not g["card_id"] and not g["skipped"] for g in groups.values())
    summary = {
        "input_rows": len(rows),
        "new": sum(old is None for _, old, _ in actions),
        "existing": sum(old is not None for _, old, _ in actions),
        "conflicts": conflicts,
        "unresolved_groups": unresolved,
        "omitted_rows": sum(groups[r["group"]]["skipped"] for r in rows),
        "duplicates": len(rows) - len(seen),
        "categories": dict(Counter(r["facts"]["category"] for r in rows)),
    }
    digest = fingerprint(
        {
            "rows": [[r["key"], r["occurred_at"].isoformat(), r["facts"]] for r in rows],
            "groups": groups,
            "summary": summary,
        }
    )
    return {
        "summary": summary,
        "groups": list(groups.values()),
        "plan_sha256": digest,
        "_actions": actions,
    }


def commit(session, source, rows, mapping, actor, expected):
    if not isinstance(expected, str) or not re.fullmatch(r"[a-f0-9]{64}", expected):
        raise ValueError("PREVIEW_REQUIRED")
    if not actor.active or actor.role not in {"admin", "editor"}:
        raise ValueError("EDITOR_REQUIRED")
    if session.bind.dialect.name == "postgresql":
        session.execute(
            text("SELECT pg_advisory_xact_lock(:key)"),
            {"key": source_lock_id(fingerprint([source, "fuel-purchases"]))},
        )
    # Lock registry rows so a mapping cannot change between preview validation and write.
    session.scalars(
        select(FuelCard)
        .where(FuelCard.source_account == source)
        .order_by(FuelCard.id)
        .with_for_update()
        .execution_options(populate_existing=True)
    ).all()
    current = plan(session, source, rows, mapping)
    if current["summary"]["conflicts"] or current["summary"]["unresolved_groups"]:
        raise ValueError("UNRESOLVED_IMPORT")
    if not current["summary"]["new"] and current["summary"]["existing"]:
        return current["summary"]
    if current["plan_sha256"] != expected:
        raise ValueError("PREVIEW_CHANGED")
    now, affected = datetime.now(UTC), set()
    for row, previous, card_id in current["_actions"]:
        if previous:
            continue
        session.add(
            FuelPurchase(
                source_account=source,
                source_key=row["key"],
                source_file_hash=row["file_hash"],
                source_row=row["row"],
                card_id=UUID(card_id),
                occurred_at=row["occurred_at"],
                facts=row["facts"],
                imported_by=actor.id,
                imported_at=now,
            )
        )
        affected.add(UUID(card_id))
    for card_id in affected:
        audit(session, session.get(FuelCard, card_id), actor, "purchases_imported")
    session.flush()
    return current["summary"]
