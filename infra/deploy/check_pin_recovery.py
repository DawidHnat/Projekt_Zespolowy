"""Opt-in recovery rehearsal; creates only disposable databases on loopback.

Run with the reviewed fuel-card backend on PYTHONPATH. No real service accounts,
SMTP, WEBFLEET, keys or databases are read. Only safe scenario results reach stdout.
"""

import argparse
import io
import json
import logging
import os
import secrets
import subprocess
import sys
import tempfile
from contextlib import contextmanager
from pathlib import Path
from uuid import uuid4

from pin_keys import generate, read_ring, verify_backup, write_ring


class RehearsalError(Exception):
    pass


def require(condition, code):
    if not condition:
        raise RehearsalError(code)


def command(args, environment):
    result = subprocess.run(args, env=environment, capture_output=True, timeout=120, check=False)
    require(result.returncode == 0, "database_command_failed")


@contextmanager
def databases(host, port, user):
    import psycopg
    from psycopg import sql

    # There is no caller-supplied database name, password or arbitrary remote URL.
    names = ["fleet_flow_test_pin_" + uuid4().hex for _ in range(2)]
    created = []
    with psycopg.connect(host=host, port=port, user=user, dbname="postgres", autocommit=True) as db:
        try:
            for name in names:
                db.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
                created.append(name)
            yield names
        finally:
            for name in created:
                db.execute(sql.SQL("DROP DATABASE {} WITH (FORCE)").format(sql.Identifier(name)))


def rehearse(args):
    from dataclasses import replace

    from app.core.settings import Settings
    from app.main import create_app
    from app.modules.auth.models import User
    from app.modules.auth.service import password_hasher
    from app.modules.fuel_cards.models import CardAudit, FuelCard
    from cryptography.fernet import Fernet
    from fastapi.testclient import TestClient
    from sqlalchemy import create_engine, select
    from sqlalchemy.engine import URL

    require(args.host in {"127.0.0.1", "::1"}, "loopback_required")
    require(1 <= args.port <= 65535, "invalid_port")
    origin = {"Origin": "http://127.0.0.1:5173"}
    base = "/api/v1/fuel-cards"
    password = secrets.token_urlsafe(32)
    value = "".join(str(secrets.randbelow(10)) for _ in range(16))
    log = io.StringIO()
    handler = logging.StreamHandler(log)
    logging.getLogger().addHandler(handler)
    results = []
    try:
        with tempfile.TemporaryDirectory(prefix="fleet-pin-recovery-") as temporary:
            directory = Path(temporary).resolve()
            secret_dir, dump_dir = directory / "keys", directory / "dumps"
            secret_dir.mkdir(mode=0o700)
            dump_dir.mkdir(mode=0o700)
            active, backup, recovered = (
                secret_dir / name for name in ("active", "backup", "restored")
            )
            generate(active)
            write_ring(backup, read_ring(active))
            verify_backup(active, backup)
            keyring = read_ring(active)
            with databases(args.host, args.port, args.user) as (source, restored):
                url = URL.create(
                    "postgresql+psycopg",
                    username=args.user,
                    host=args.host,
                    port=args.port,
                    database=source,
                ).render_as_string(hide_password=False)
                env = {
                    "PATH": os.environ["PATH"],
                    "HOME": os.environ["HOME"],
                    "DATABASE_URL": url,
                    "SYNC_ENABLED": "false",
                    "PYTHONPATH": str(Path.cwd()),
                    "PYTHONDONTWRITEBYTECODE": "1",
                    # Do not inherit credentials, pg service files or production integrations.
                    "PGHOST": args.host,
                    "PGPORT": str(args.port),
                    "PGUSER": args.user,
                    "PGPASSFILE": os.devnull,
                    "PGSERVICEFILE": os.devnull,
                }
                command([sys.executable, "-m", "alembic", "upgrade", "head"], env)
                settings = Settings(url, fuel_pin_keys=keyring)
                engine = create_engine(url)
                application = create_app(settings, engine=engine)
                with application.state.sessions() as session:
                    for role in ("admin", "editor", "viewer"):
                        session.add(
                            User(
                                username="synthetic-" + role,
                                display_name="Próba " + role,
                                role=role,
                                password_hash=password_hasher.hash(password),
                            )
                        )
                    session.commit()
                with TestClient(application) as client:
                    login(client, "admin", password)
                    response = client.post(
                        base,
                        headers=origin,
                        json={
                            "request_id": str(uuid4()),
                            "identifier": uuid4().hex,
                            "name": "Próba infrastruktury",
                            "operator": "SYNTHETIC",
                            "last_four": "0012",
                            "kind": "other",
                            "status": "active",
                            "expires_on": None,
                            "vehicle_id": None,
                            "archived": False,
                        },
                    )
                    require(response.status_code == 201, "registry_create_failed")
                    identity = response.json()["id"]
                    pin_path = f"{base}/{identity}/pin"
                    payload = {"version": 1, "request_id": str(uuid4()), "pin": value}
                    application.state.settings = replace(settings, fuel_pin_keys=())
                    require(
                        client.put(pin_path, headers=origin, json=payload).status_code == 503,
                        "missing_key_not_closed",
                    )
                    require(
                        client.get(f"{base}/{identity}").json()["version"] == 1,
                        "missing_key_mutated_card",
                    )
                    require(client.get(base).status_code == 200, "registry_requires_key")
                    application.state.settings = settings
                    first = client.put(pin_path, headers=origin, json=payload)
                    require(first.status_code == 200, "pin_write_failed")
                    require(
                        client.put(pin_path, headers=origin, json=payload).json() == first.json(),
                        "retry_not_idempotent",
                    )
                    reveal = client.post(pin_path + "/reveal", headers=origin)
                    require(reveal.status_code == 200, "admin_reveal_failed")
                    require(
                        secrets.compare_digest(reveal.json()["pin"], value),
                        "pin_mismatch",
                    )
                    require(
                        reveal.headers.get("cache-control") == "no-store",
                        "pin_cacheable",
                    )
                    application.state.settings = replace(
                        settings, webfleet_account="synthetic-other-source"
                    )
                    require(
                        client.get(f"{base}/{identity}").status_code == 404,
                        "source_isolation_failed",
                    )
                    require(
                        client.post(pin_path + "/reveal", headers=origin).status_code == 404,
                        "pin_source_isolation_failed",
                    )
                    application.state.settings = settings
                    require(
                        client.post(
                            pin_path + "/reveal",
                            headers={"Origin": "https://bad.invalid"},
                        ).status_code
                        == 403,
                        "origin_not_enforced",
                    )
                    ordinary = client.get(base).text + client.get(f"{base}/{identity}").text
                    audit = client.get(f"{base}/{identity}/access-log").text
                    require(
                        value not in ordinary + audit and "ciphertext" not in ordinary,
                        "ordinary_response_leaks",
                    )
                    for role in ("editor", "viewer"):
                        login(client, role, password)
                        require(
                            client.post(pin_path + "/reveal", headers=origin).status_code == 403,
                            "non_admin_reveal",
                        )
                        require(
                            client.put(pin_path, headers=origin, json=payload).status_code == 403,
                            "non_admin_write",
                        )
                        require(
                            client.get(f"{base}/{identity}/access-log").status_code == 403,
                            "non_admin_audit",
                        )
                results.extend(
                    [
                        "missing_key_and_registry",
                        "admin_only_origin_no_store",
                        "source_isolation",
                        "audit_and_ordinary_responses",
                        "idempotent_write",
                    ]
                )
                engine.dispose()
                dump = dump_dir / "synthetic.dump"
                # The tool creates no readable dump, even with a permissive shell umask.
                with dump.open("xb"):
                    dump.chmod(0o600)
                command(
                    [
                        str(args.pg_bin_dir / "pg_dump"),
                        "-Fc",
                        "--dbname",
                        source,
                        "--file",
                        str(dump),
                    ],
                    env,
                )
                require(
                    all(key.encode() not in dump.read_bytes() for key in keyring),
                    "dump_contains_key",
                )
                active.unlink()
                write_ring(recovered, read_ring(backup))
                command(
                    [
                        str(args.pg_bin_dir / "pg_restore"),
                        "--exit-on-error",
                        "--no-owner",
                        "--no-acl",
                        "--dbname",
                        restored,
                        str(dump),
                    ],
                    env,
                )
                restored_url = URL.create(
                    "postgresql+psycopg",
                    username=args.user,
                    host=args.host,
                    port=args.port,
                    database=restored,
                ).render_as_string(hide_password=False)
                restored_engine = create_engine(restored_url)
                restored_settings = Settings(restored_url, fuel_pin_keys=read_ring(recovered))
                restored_app = create_app(restored_settings, engine=restored_engine)
                try:
                    with TestClient(restored_app) as client:
                        login(client, "admin", password)
                        reveal = client.post(pin_path + "/reveal", headers=origin)
                        require(
                            reveal.status_code == 200
                            and secrets.compare_digest(reveal.json()["pin"], value),
                            "restored_pin_unreadable",
                        )
                        require(
                            client.put(pin_path, headers=origin, json=payload).json()
                            == first.json(),
                            "restored_retry_not_idempotent",
                        )
                        restored_app.state.settings = replace(
                            restored_settings,
                            fuel_pin_keys=(Fernet.generate_key().decode(),),
                        )
                        require(
                            client.post(pin_path + "/reveal", headers=origin).status_code == 503,
                            "wrong_key_not_closed",
                        )
                        rotated = secret_dir / "rotated"
                        generate(rotated, recovered)
                        restored_app.state.settings = replace(
                            restored_settings, fuel_pin_keys=read_ring(rotated)
                        )
                        require(
                            client.post(pin_path + "/reveal", headers=origin).status_code == 200,
                            "old_ciphertext_lost_on_rotation",
                        )
                        require(
                            client.put(pin_path, headers=origin, json=payload).json()
                            == first.json(),
                            "old_retry_lost_on_rotation",
                        )
                        fresh = {"version": 2, "request_id": str(uuid4()), "pin": value}
                        require(
                            client.put(pin_path, headers=origin, json=fresh).status_code == 200,
                            "new_primary_write_failed",
                        )
                        with restored_app.state.sessions() as session:
                            card = session.scalar(select(FuelCard))
                            # A new write must use the new primary key.
                            decrypted = Fernet(read_ring(rotated)[0]).decrypt(
                                card.pin_ciphertext.encode()
                            )
                            require(
                                json.loads(decrypted)["pin"] == value,
                                "new_primary_unused",
                            )
                            require(
                                session.scalar(
                                    select(CardAudit).where(CardAudit.action == "pin_denied")
                                )
                                is not None,
                                "denial_audit_missing",
                            )
                    results.extend(
                        [
                            "pg_dump_pg_restore_separate_key",
                            "restored_retry",
                            "wrong_key_fail_closed",
                            "rotation_old_cipher_and_retry",
                            "new_primary_write",
                        ]
                    )
                    require(
                        all(key not in log.getvalue() for key in (*keyring, *read_ring(rotated))),
                        "log_contains_key",
                    )
                    require(value not in log.getvalue(), "log_contains_pin")
                    results.append("logs_without_pin_or_key")
                finally:
                    restored_engine.dispose()
    finally:
        logging.getLogger().removeHandler(handler)
    return {
        "status": "pass",
        "scenarios": results,
        "customer_data": False,
        "live_integrations": False,
        "operational_activation": False,
    }


def login(client, role, password):
    # A fresh session for every role. Never print a response/body on assertion failure.
    client.cookies.clear()
    result = client.post(
        "/api/v1/auth/login",
        headers={"Origin": "http://127.0.0.1:5173"},
        json={"username": "synthetic-" + role, "password": password},
    )
    require(result.status_code == 200, "synthetic_login_failed")


def main():
    parser = argparse.ArgumentParser(
        description="Izolowana próba odtworzenia PIN; bez danych klientów"
    )
    parser.add_argument("--host", choices=["127.0.0.1", "::1"], default="127.0.0.1")
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--user", required=True)
    parser.add_argument("--pg-bin-dir", type=Path, required=True)
    args = parser.parse_args()
    try:
        print(json.dumps(rehearse(args)))
        return 0
    except RehearsalError as error:
        print(json.dumps({"status": "fail", "code": str(error)}))
    except ImportError:
        print(json.dumps({"status": "fail", "code": "fuel_backend_or_dependencies_missing"}))
    except Exception:  # noqa: BLE001 -- granica procesu nie może wypisywać sekretów z wyjątków.
        # Driver/parser/crypto exceptions can contain data; do not emit tracebacks.
        print(json.dumps({"status": "fail", "code": "recovery_check_failed"}))
    return 1


if __name__ == "__main__":
    sys.exit(main())
