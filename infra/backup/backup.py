#!/usr/bin/env python3
"""Encrypted PostgreSQL backups. Never print subprocess output or environment values."""

import fcntl
import hashlib
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tarfile
import tempfile
import time
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4


class BackupError(Exception):
    pass


def run(args, *, output=None):
    try:
        result = subprocess.run(
            args, check=True, stdout=output or subprocess.PIPE, stderr=subprocess.PIPE
        )
    except (OSError, subprocess.CalledProcessError):
        raise BackupError("command_failed") from None
    return result.stdout


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def validate_repository():
    repository = os.environ.get("RESTIC_REPOSITORY", "")
    # A local directory on the same VPS cannot satisfy the off-site requirement.
    if not repository.startswith(
        ("s3:https://", "sftp:", "rest:https://", "azure:", "gs:", "b2:")
    ):
        raise BackupError("remote_repository_required")
    password = Path(os.environ.get("RESTIC_PASSWORD_FILE", ""))
    if not password.is_absolute() or not password.is_file():
        raise BackupError("password_file_required")
    if password.stat().st_mode & 0o077:
        raise BackupError("password_file_permissions")


def restic(*args, output=None):
    return run(["restic", "--no-cache", *args], output=output)


@contextmanager
def locked_state(path):
    path.mkdir(parents=True, exist_ok=True, mode=0o700)
    if path.is_symlink() or path.stat().st_mode & 0o077:
        raise BackupError("state_directory_permissions")
    with (path / "operation.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise BackupError("operation_in_progress") from None
        yield


def mark_success(state, operation, **extra):
    payload = {"completed_at": datetime.now(UTC).isoformat(), **extra}
    temporary = state / f".{operation}.json"
    temporary.write_text(json.dumps(payload) + "\n")
    temporary.replace(state / f"last-{operation}.json")


def compose_command():
    base = Path(os.environ.get("FLEET_FLOW_BASE", "/opt/fleet-flow"))
    release = (base / "current").resolve(strict=True)
    revision = (release / "commit").read_text().strip()
    if not re.fullmatch(r"[0-9a-f]{40}", revision):
        raise BackupError("invalid_release")
    os.environ["FLEET_FLOW_BUILD_SHA"] = revision
    os.environ["FLEET_FLOW_ENV_FILE"] = str(base / "shared/runtime.env")
    return [
        "docker",
        "compose",
        "-p",
        "fleet-flow",
        "--env-file",
        os.environ["FLEET_FLOW_ENV_FILE"],
        "-f",
        str(release / "infra/deploy/compose.yml"),
        "exec",
        "-T",
        "database",
    ], revision


def snapshot_paths(snapshot):
    if snapshot != "latest" and not re.fullmatch(r"[0-9a-f]{8,64}", snapshot):
        raise BackupError("invalid_snapshot")
    # Resolve latest only within this application's backup stream, also on a new host.
    snapshots = json.loads(
        restic("snapshots", "--json", "--tag", "fleet-flow-postgres", snapshot)
    )
    if not snapshots:
        raise BackupError("snapshot_missing")
    selected = max(snapshots, key=lambda item: item["time"])
    if len(selected["paths"]) != 1 or not selected["paths"][0].endswith("/payload"):
        raise BackupError("invalid_snapshot_paths")
    return selected["id"], selected["paths"][0]


def retention_counts():
    """Return bounded retention counts from env (defaults 7d/4w/6m; configurable for SCRUM-198)."""
    defaults = (
        ("BACKUP_KEEP_DAILY", 7, 1, 90),
        ("BACKUP_KEEP_WEEKLY", 4, 0, 52),
        ("BACKUP_KEEP_MONTHLY", 6, 0, 24),
    )
    values = []
    for name, default, lo, hi in defaults:
        raw = os.environ.get(name, "").strip()
        if not raw:
            values.append(default)
            continue
        try:
            num = int(raw)
        except ValueError:
            raise BackupError("invalid_retention") from None
        if not (lo <= num <= hi):
            raise BackupError("invalid_retention")
        values.append(num)
    return tuple(values)


def archive_uploads(uploads_dir: Path, target_tar: Path) -> tuple[str, dict[str, str]]:
    """Archive private uploads directory deterministically (refusing symlinks) and return digests."""
    root = uploads_dir.resolve(strict=True)
    if not root.is_dir():
        raise BackupError("invalid_uploads_dir")
    files: dict[str, str] = {}
    with tarfile.open(target_tar, "w:gz") as archive:
        for path in sorted(root.rglob("*")):
            if path.is_symlink():
                raise BackupError("uploads_symlink_rejected")
            if not path.is_file():
                continue
            rel = path.relative_to(root).as_posix()
            files[rel] = digest(path)
            archive.add(path, arcname=rel, recursive=False)
    return digest(target_tar), files


def verify_and_extract_uploads(
    archive_path: Path, expected_sha256: str, expected_files: dict[str, str], dest: Path
) -> set[str]:
    """Verify uploads archive digest, safely extract without traversal, and verify every file."""
    if digest(archive_path) != expected_sha256:
        raise BackupError("uploads_checksum_mismatch")
    dest.mkdir(parents=True, exist_ok=True, mode=0o700)
    dest_root = dest.resolve()
    restored: set[str] = set()
    with tarfile.open(archive_path, "r:gz") as archive:
        for member in archive.getmembers():
            if (
                member.issym()
                or member.islnk()
                or member.name.startswith("/")
                or ".." in Path(member.name).parts
            ):
                raise BackupError("uploads_unsafe_member")
            if not member.isfile():
                continue
            target = (dest_root / member.name).resolve()
            if dest_root not in target.parents:
                raise BackupError("uploads_unsafe_member")
            target.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
            extracted = archive.extractfile(member)
            if extracted is None:
                raise BackupError("uploads_corrupt_archive")
            target.write_bytes(extracted.read())
            rel = target.relative_to(dest_root).as_posix()
            if expected_files.get(rel) != digest(target):
                raise BackupError("uploads_file_checksum_mismatch")
            restored.add(rel)
    if restored != set(expected_files.keys()):
        raise BackupError("uploads_manifest_mismatch")
    return restored


def verify_attachment_consistency(
    db_storage_keys: list[str], restored_files: set[str]
) -> None:
    """Confirm every DB vehicle_attachments.storage_key exists in the restored uploads archive."""
    missing = [key for key in db_storage_keys if key and key not in restored_files]
    if missing:
        raise BackupError("uploads_attachment_missing")


def download(snapshot, target):
    identity, path = snapshot_paths(snapshot)
    manifest = json.loads(restic("dump", identity, f"{path}/manifest.json"))
    expected = manifest.get("sha256", "")
    if not re.fullmatch(r"[0-9a-f]{64}", expected):
        raise BackupError("invalid_manifest")
    dump = target / "fleet-flow.dump"
    with dump.open("wb") as stream:
        restic("dump", identity, f"{path}/fleet-flow.dump", output=stream)
    if digest(dump) != expected:
        raise BackupError("checksum_mismatch")
    uploads_expected = manifest.get("uploads_sha256")
    if uploads_expected:
        if not re.fullmatch(r"[0-9a-f]{64}", uploads_expected):
            raise BackupError("invalid_manifest")
        uploads_files = manifest.get("uploads_files")
        if not isinstance(uploads_files, dict):
            raise BackupError("invalid_manifest")
        uploads_tar = target / "uploads.tar.gz"
        with uploads_tar.open("wb") as stream:
            restic("dump", identity, f"{path}/uploads.tar.gz", output=stream)
        verify_and_extract_uploads(
            uploads_tar, uploads_expected, uploads_files, target / "uploads-restored"
        )
    return dump, identity


def backup(state):
    command, revision = compose_command()
    keep_daily, keep_weekly, keep_monthly = retention_counts()
    uploads_env = os.environ.get("FLEET_FLOW_UPLOADS_DIR", "").strip()
    payload = state / "payload"
    # Interrupted runs may leave an incomplete dump. Never reuse it.
    if payload.exists():
        shutil.rmtree(payload)
    payload.mkdir(mode=0o700)
    try:
        dump = payload / "fleet-flow.dump"
        with dump.open("wb") as stream:
            run(
                command
                + ["sh", "-c", 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc'],
                output=stream,
            )
        if dump.stat().st_size == 0:
            raise BackupError("empty_dump")
        manifest_data = {
            "sha256": digest(dump),
            "revision": revision,
            "created_at": datetime.now(UTC).isoformat(),
        }
        if uploads_env:
            uploads_sha, uploads_files = archive_uploads(
                Path(uploads_env), payload / "uploads.tar.gz"
            )
            manifest_data["uploads_sha256"] = uploads_sha
            manifest_data["uploads_files"] = uploads_files
        (payload / "manifest.json").write_text(json.dumps(manifest_data))
        result = restic(
            "backup",
            "--json",
            "--host",
            "fleet-flow",
            "--tag",
            "fleet-flow-postgres",
            str(payload),
        )
        summaries = [json.loads(line) for line in result.splitlines() if line.strip()]
        identities = [
            item["snapshot_id"] for item in summaries if item.get("snapshot_id")
        ]
        if not identities:
            raise BackupError("snapshot_not_created")
        with tempfile.TemporaryDirectory(dir=state) as directory:
            _, identity = download(identities[-1], Path(directory))
        restic("check")
        # Prune only after downloading and verifying the newly uploaded snapshot.
        restic(
            "forget",
            "--host",
            "fleet-flow",
            "--tag",
            "fleet-flow-postgres",
            "--path",
            str(payload),
            "--keep-daily",
            str(keep_daily),
            "--keep-weekly",
            str(keep_weekly),
            "--keep-monthly",
            str(keep_monthly),
            "--prune",
        )
        mark_success(
            state,
            "backup",
            snapshot=identity,
            revision=revision,
            uploads_included=bool(uploads_env),
        )
    finally:
        shutil.rmtree(payload, ignore_errors=True)


def restore_check(state, snapshot):
    with tempfile.TemporaryDirectory(dir=state) as directory:
        dump, identity = download(snapshot, Path(directory))
        name = "fleet-flow-restore-" + uuid4().hex
        try:
            # Disposable PostgreSQL, no network, ports or persistent volume. Never the app DB.
            run(
                [
                    "docker",
                    "run",
                    "-d",
                    "--rm",
                    "--name",
                    name,
                    "--network",
                    "none",
                    "--tmpfs",
                    "/var/lib/postgresql/data:rw,nosuid,noexec",
                    "-e",
                    "POSTGRES_HOST_AUTH_METHOD=trust",
                    "postgres:17-alpine",
                ]
            )
            for attempt in range(60):
                try:
                    run(["docker", "exec", name, "pg_isready", "-U", "postgres"])
                    break
                except BackupError:
                    if attempt == 59:
                        raise BackupError("restore_database_unavailable") from None
                    time.sleep(1)
            with dump.open("rb") as stream:
                try:
                    subprocess.run(
                        [
                            "docker",
                            "exec",
                            "-i",
                            name,
                            "pg_restore",
                            "--exit-on-error",
                            "--no-owner",
                            "--no-privileges",
                            "-U",
                            "postgres",
                            "-d",
                            "postgres",
                        ],
                        stdin=stream,
                        capture_output=True,
                        check=True,
                    )
                except (OSError, subprocess.CalledProcessError):
                    raise BackupError("restore_failed") from None
            run(
                [
                    "docker",
                    "exec",
                    name,
                    "psql",
                    "-U",
                    "postgres",
                    "-d",
                    "postgres",
                    "-v",
                    "ON_ERROR_STOP=1",
                    "-c",
                    "SELECT version_num FROM alembic_version; SELECT count(*) FROM vehicles;",
                ]
            )
            uploads_restored = Path(directory) / "uploads-restored"
            if uploads_restored.is_dir():
                keys_out = run(
                    [
                        "docker",
                        "exec",
                        name,
                        "psql",
                        "-U",
                        "postgres",
                        "-d",
                        "postgres",
                        "-At",
                        "-c",
                        "SELECT storage_key FROM vehicle_attachments WHERE storage_key IS NOT NULL;",
                    ]
                )
                db_keys = [
                    line.strip()
                    for line in keys_out.decode().splitlines()
                    if line.strip()
                ]
                restored_rel = {
                    p.relative_to(uploads_restored).as_posix()
                    for p in uploads_restored.rglob("*")
                    if p.is_file()
                }
                verify_attachment_consistency(db_keys, restored_rel)
        finally:
            # Cleanup failure must also make the operation fail (possible plaintext DB remains).
            run(["docker", "rm", "-f", name])
        mark_success(state, "restore", snapshot=identity)


def interrupt_operation(_signal, _frame):
    # Let finally blocks remove plaintext and the detached restore container.
    # Repeated stop requests must not interrupt that cleanup.
    signal.signal(signal.SIGTERM, signal.SIG_IGN)
    raise BackupError("operation_interrupted")


def main():
    os.umask(0o077)
    previous_sigterm = signal.signal(signal.SIGTERM, interrupt_operation)
    try:
        if (
            len(sys.argv) < 2
            or sys.argv[1] not in ("backup", "restore-check")
            or len(sys.argv) > 3
        ):
            raise BackupError("usage_backup_or_restore_check")
        validate_repository()
        state = Path(
            os.environ.get("FLEET_FLOW_BACKUP_STATE", "/var/lib/fleet-flow-backup")
        )
        with locked_state(state):
            if sys.argv[1] == "backup":
                backup(state)
            else:
                restore_check(state, sys.argv[2] if len(sys.argv) == 3 else "latest")
        print(
            json.dumps(
                {"event": "backup_operation_succeeded", "operation": sys.argv[1]}
            )
        )
        return 0
    except BackupError as error:
        print(
            json.dumps({"event": "backup_operation_failed", "code": str(error)}),
            file=sys.stderr,
        )
    except Exception:  # noqa: BLE001
        print(
            '{"event":"backup_operation_failed","code":"unexpected_error"}',
            file=sys.stderr,
        )
    finally:
        signal.signal(signal.SIGTERM, previous_sigterm)
    return 1


if __name__ == "__main__":
    sys.exit(main())
