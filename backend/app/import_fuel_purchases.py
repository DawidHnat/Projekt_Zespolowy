"""Operator CLI: private preview, explicit card mapping, then exact atomic commit."""

import argparse
import json
import os
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import make_engine
from app.core.settings import Settings
from app.modules.auth.models import User
from app.modules.fleet.sync import account_key
from app.modules.fuel_cards.purchase_import import commit, plan
from app.modules.fuel_cards.purchase_parser import LIMIT, parse


def main():
    args = argparse.ArgumentParser()
    args.add_argument("files", nargs="+", type=Path)
    args.add_argument("--operator", choices=["MOL", "ORLEN"], required=True)
    args.add_argument("--actor", required=True)
    args.add_argument("--orlen-pln-gross", action="store_true")
    args.add_argument("--mapping", type=Path)
    args.add_argument("--preview-out", type=Path)
    args.add_argument("--expected-plan")
    args.add_argument("--commit", action="store_true")
    options = args.parse_args()
    engine = None
    try:
        if len(options.files) > 20 or len(set(options.files)) != len(options.files):
            raise ValueError("IMPORT_LIMIT")
        rows, total = [], 0
        for path in options.files:
            with path.open("rb") as handle:
                content = handle.read(LIMIT + 1)
            total += len(content)
            if total > 20_000_000:
                raise ValueError("IMPORT_LIMIT")
            rows.extend(parse(content, options.operator, orlen_pln_gross=options.orlen_pln_gross))
        if len(rows) > 50_000:
            raise ValueError("IMPORT_LIMIT")
        mapping = json.loads(options.mapping.read_text()) if options.mapping else {}
        if not isinstance(mapping, dict) or not all(
            isinstance(k, str) and (v is None or isinstance(v, str)) for k, v in mapping.items()
        ):
            raise ValueError("INVALID_MAPPING")
        settings = Settings.from_environment()
        engine = make_engine(settings)
        source = account_key(settings.webfleet_account)
        with Session(engine) as session:
            actor = session.scalar(select(User).where(User.username == options.actor))
            if not actor or not actor.active or actor.role not in {"admin", "editor"}:
                raise ValueError("EDITOR_REQUIRED")
            if options.commit:
                result = commit(session, source, rows, mapping, actor, options.expected_plan)
                session.commit()
            else:
                preview = plan(session, source, rows, mapping)
                result = preview["summary"]
                if options.preview_out:
                    fd = os.open(options.preview_out, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
                    with os.fdopen(fd, "w") as handle:
                        json.dump(
                            {k: v for k, v in preview.items() if not k.startswith("_")},
                            handle,
                            ensure_ascii=False,
                            indent=2,
                        )
                result = {**result, "plan_sha256": preview["plan_sha256"]}
            print(json.dumps(result))
        return 0
    except Exception:
        # Workbook cells, source card numbers and database credentials never enter stdout.
        print(json.dumps({"error": "FUEL_IMPORT_FAILED"}))
        return 2
    finally:
        if engine is not None:
            engine.dispose()


if __name__ == "__main__":
    raise SystemExit(main())
