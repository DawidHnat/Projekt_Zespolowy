"""Jawne operacje operatora; bez domyślnego klucza, bazy i wypisywania sekretów."""

import argparse
import base64
import binascii
import hashlib
import json
import os
import re
import secrets
import stat
import sys
from pathlib import Path

VARIABLE = "FUEL_CARD_PIN_KEYS="


class KeyFileError(Exception):
    pass


def private_parent(path: Path) -> Path:
    if not path.is_absolute() or path != path.resolve():
        raise KeyFileError("absolute_path_without_symlinks_required")
    parent = path.parent
    # Never write an operational key into a checkout or its release dump directory.
    if any((directory / ".git").exists() for directory in [parent, *parent.parents]):
        raise KeyFileError("key_inside_git_checkout")
    if any(part in {"backups", "dumps", ".git"} for part in path.parts):
        raise KeyFileError("key_inside_database_backup_directory")
    info = parent.stat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.geteuid():
        raise KeyFileError("private_directory_owner_required")
    if stat.S_IMODE(info.st_mode) != 0o700:
        raise KeyFileError("directory_mode_0700_required")
    return parent


def decode_ring(raw: bytes) -> tuple[str, ...]:
    try:
        text = raw.decode("ascii")
        line = re.fullmatch(r"FUEL_CARD_PIN_KEYS=([^\r\n]+)\n?", text)
        if line is None:
            raise ValueError
        keys = json.loads(line.group(1))
        if not isinstance(keys, list) or not 1 <= len(keys) <= 4:
            raise ValueError
        for key in keys:
            if not isinstance(key, str) or not re.fullmatch(r"[A-Za-z0-9_-]{43}=", key):
                raise ValueError
            decoded = base64.b64decode(key, altchars=b"-_", validate=True)
            if len(decoded) != 32 or base64.urlsafe_b64encode(decoded).decode() != key:
                raise ValueError
        if len(set(keys)) != len(keys):
            raise ValueError
        return tuple(keys)
    except (ValueError, UnicodeError, TypeError, binascii.Error):
        raise KeyFileError("invalid_keyring") from None


def read_ring(path: Path) -> tuple[str, ...]:
    private_parent(path)
    descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(descriptor, "rb") as stream:
        info = os.fstat(stream.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
            raise KeyFileError("regular_file_without_hardlinks_required")
        if info.st_uid != os.geteuid() or stat.S_IMODE(info.st_mode) != 0o600:
            raise KeyFileError("key_file_owner_and_mode_0600_required")
        raw = stream.read(1025)
    if len(raw) > 1024:
        raise KeyFileError("invalid_keyring")
    return decode_ring(raw)


def write_ring(path: Path, keys: tuple[str, ...]) -> None:
    parent = private_parent(path)
    raw = (VARIABLE + json.dumps(keys, separators=(",", ":")) + "\n").encode("ascii")
    decode_ring(raw)
    temporary = parent / (".pin-stage-" + secrets.token_hex(16))
    descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    try:
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
        # Publish only a complete file and never replace an existing key or symlink.
        os.link(temporary, path, follow_symlinks=False)
    finally:
        temporary.unlink(missing_ok=True)
    directory = os.open(parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        os.fsync(directory)
    finally:
        os.close(directory)


def generate(path: Path, previous: Path | None = None) -> tuple[str, ...]:
    keys = read_ring(previous) if previous else ()
    if len(keys) >= 4:
        raise KeyFileError("rotation_limit_requires_operator_plan")
    new_key = base64.urlsafe_b64encode(secrets.token_bytes(32)).decode("ascii")
    result = (new_key, *keys)
    write_ring(path, result)
    return result


def verify_backup(source: Path, backup: Path) -> dict:
    original = read_ring(source)
    recovered = read_ring(backup)
    if source.samefile(backup):
        raise KeyFileError("independent_copy_required")
    if not secrets.compare_digest(json.dumps(original), json.dumps(recovered)):
        raise KeyFileError("backup_mismatch")
    # A digest identifies a high-entropy keyring, never a low-entropy PIN.
    digest = hashlib.sha256(json.dumps(original, separators=(",", ":")).encode()).hexdigest()
    return {"status": "pass", "key_count": len(original), "keyring_id": digest}


def release_ready(release: Path, approved_sha: str) -> dict:
    if not re.fullmatch(r"[0-9a-f]{40}", approved_sha):
        raise KeyFileError("invalid_approved_revision")
    root = release.resolve(strict=True)
    if (root / "commit").read_text().strip() != approved_sha:
        raise KeyFileError("release_revision_mismatch")
    required = [
        "backend/app/modules/fuel_cards/vault.py",
        "backend/app/modules/fuel_cards/router.py",
        "backend/app/modules/fuel_cards/models.py",
    ]
    if not all((root / name).is_file() for name in required):
        raise KeyFileError("fuel_module_not_deployed")
    compose = (root / "infra/deploy/compose.yml").read_text()
    if "FLEET_FLOW_FUEL_PIN_ENV_FILE" not in compose:
        raise KeyFileError("dedicated_key_file_not_wired")
    return {"status": "pass", "release_sha": approved_sha}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Prywatne klucze PIN — operacje bez bazy i SMTP")
    commands = parser.add_subparsers(dest="command", required=True)
    create = commands.add_parser(
        "generate", help="Utwórz nowy plik, nigdy nie nadpisuj istniejącego"
    )
    create.add_argument("--output", type=Path, required=True)
    create.add_argument(
        "--previous", type=Path, help="Zachowaj wszystkie stare klucze przy rotacji"
    )
    copy = commands.add_parser("copy", help="Oddzielna kopia/odtworzenie, bez nadpisywania")
    copy.add_argument("--source", type=Path, required=True)
    copy.add_argument("--output", type=Path, required=True)
    verify = commands.add_parser("verify", help="Porównaj kopię bez wypisywania wartości")
    verify.add_argument("--source", type=Path, required=True)
    verify.add_argument("--backup", type=Path, required=True)
    preflight = commands.add_parser(
        "preflight", help="Sprawdź wersję przed aktywacją przez operatora"
    )
    preflight.add_argument("--release-dir", type=Path, required=True)
    preflight.add_argument("--approved-sha", required=True)
    args = parser.parse_args(argv)
    try:
        if args.command == "generate":
            result = {
                "status": "pass",
                "key_count": len(generate(args.output, args.previous)),
            }
        elif args.command == "copy":
            write_ring(args.output, read_ring(args.source))
            result = verify_backup(args.source, args.output)
        elif args.command == "verify":
            result = verify_backup(args.source, args.backup)
        else:
            result = release_ready(args.release_dir, args.approved_sha)
        print(json.dumps(result))
        return 0
    except KeyFileError as error:
        print(json.dumps({"status": "fail", "code": str(error)}))
    except FileExistsError:
        print(json.dumps({"status": "fail", "code": "output_already_exists"}))
    except OSError:
        print(json.dumps({"status": "fail", "code": "private_file_operation_failed"}))
    return 1


if __name__ == "__main__":
    sys.exit(main())
