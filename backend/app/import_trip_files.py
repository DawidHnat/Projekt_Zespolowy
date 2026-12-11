"""Private operator interface: preview first, then commit the exact reviewed plan."""

import argparse
import json
import os
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.database import make_engine
from app.core.settings import Settings
from app.modules.auth.models import User
from app.modules.fleet.sync import account_key
from app.modules.trips.file_import import commit, preview
from app.modules.trips.file_parser import (
    MAX_FILE_BYTES,
    MAX_FILES,
    MAX_TOTAL_BYTES,
    ReportError,
    read_reports,
)


def main(argv=None):
    parser = argparse.ArgumentParser(description="Import WEBFLEET XLSX reports from 2026")
    parser.add_argument("files", nargs="+", type=Path)
    parser.add_argument(
        "--actor", required=True, help="Existing active editor or administrator username"
    )
    parser.add_argument("--mapping", type=Path, help="Private JSON: source vehicle label to UUID")
    parser.add_argument(
        "--historical-labels",
        type=Path,
        help="Private JSON list of explicitly approved missing historical vehicles",
    )
    parser.add_argument(
        "--preview-out", type=Path, help="Private plan file, created with mode 0600"
    )
    parser.add_argument(
        "--keep-existing", action="store_true", help="Explicitly retain conflicting API facts"
    )
    parser.add_argument("--commit", action="store_true")
    parser.add_argument("--expected-plan-sha256")
    args = parser.parse_args(argv)
    engine = None
    try:
        if args.commit and not args.expected_plan_sha256:
            raise ReportError("PREVIEW_REQUIRED")
        if len(set(args.files)) != len(args.files):
            raise ReportError("DUPLICATE_INPUT_FILE")
        if len(args.files) > MAX_FILES:
            raise ReportError("IMPORT_LIMIT")
        contents = []
        total_bytes = 0
        for path in args.files:
            with path.open("rb") as handle:
                content = handle.read(MAX_FILE_BYTES + 1)
            total_bytes += len(content)
            if len(content) > MAX_FILE_BYTES or total_bytes > MAX_TOTAL_BYTES:
                raise ReportError("IMPORT_LIMIT")
            contents.append(content)
        report = read_reports(contents)
        mapping = json.loads(args.mapping.read_text()) if args.mapping else {}
        historical = (
            json.loads(args.historical_labels.read_text()) if args.historical_labels else []
        )
        if not isinstance(historical, list) or not all(isinstance(s, str) for s in historical):
            raise ReportError("INVALID_HISTORICAL_LABELS")
        if not isinstance(mapping, dict) or not all(
            isinstance(k, str) and isinstance(v, str) for k, v in mapping.items()
        ):
            raise ReportError("INVALID_MAPPING")
        settings = Settings.from_environment()
        source = account_key(settings.webfleet_account)
        engine = make_engine(settings)
        with Session(engine) as session:
            actor = session.scalar(select(User).where(User.username == args.actor))
            if actor is None or actor.role not in {"editor", "admin"} or not actor.active:
                raise ReportError("EDITOR_REQUIRED")
            if args.commit:
                result = commit(
                    session,
                    source,
                    report,
                    actor=actor,
                    expected_plan=args.expected_plan_sha256,
                    mapping=mapping,
                    keep_existing=args.keep_existing,
                    historical_labels=historical,
                )
                session.commit()
                print(json.dumps(result))
            else:
                plan = preview(
                    session,
                    source,
                    report,
                    mapping=mapping,
                    keep_existing=args.keep_existing,
                    historical_labels=historical,
                )
                safe = {k: v for k, v in plan.items() if not k.startswith("_")}
                if args.preview_out:
                    descriptor = os.open(
                        args.preview_out, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600
                    )
                    with os.fdopen(descriptor, "w") as handle:
                        json.dump(safe, handle, ensure_ascii=False, indent=2)
                # Never print vehicle labels, names, IDs, addresses or cells in terminal logs.
                print(json.dumps({"plan_sha256": plan["plan_sha256"], **plan["summary"]}))
        return 0
    except ReportError as exc:
        print(json.dumps({"error": str(exc)}))
        return 2
    except (OSError, ValueError, SQLAlchemyError):
        print(json.dumps({"error": "IMPORT_FAILED"}))
        return 2
    finally:
        if engine is not None:
            engine.dispose()


if __name__ == "__main__":
    raise SystemExit(main())
