import importlib.util
import json
import os
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

spec = importlib.util.spec_from_file_location(
    "pin_keys", Path(__file__).resolve().parents[2] / "infra/deploy/pin_keys.py"
)
keys = importlib.util.module_from_spec(spec)
spec.loader.exec_module(keys)


@pytest.fixture
def private(tmp_path):
    tmp_path.chmod(0o700)
    return tmp_path


def test_generation_copy_recovery_and_rotation_keep_old_keys(private, capsys):
    source, backup, recovered = (private / name for name in ("stage", "copy", "recovered"))
    assert keys.main(["generate", "--output", str(source)]) == 0
    original = keys.read_ring(source)
    assert len(original) == 1 and source.stat().st_mode & 0o777 == 0o600
    assert keys.main(["copy", "--source", str(source), "--output", str(backup)]) == 0
    source.unlink()  # Synthetic loss of the active key, outside Git and any real service.
    assert keys.main(["copy", "--source", str(backup), "--output", str(recovered)]) == 0
    assert keys.read_ring(recovered) == original
    rotated = private / "rotated"
    assert keys.main(["generate", "--previous", str(recovered), "--output", str(rotated)]) == 0
    assert keys.read_ring(rotated)[1:] == original
    output = capsys.readouterr()
    assert all(value not in output.out + output.err for value in keys.read_ring(rotated))


@pytest.mark.parametrize("mode", [0o400, 0o640, 0o644, 0o666])
def test_unprotected_key_file_is_rejected(private, mode):
    path = private / "key"
    keys.generate(path)
    path.chmod(mode)
    with pytest.raises(keys.KeyFileError, match="key_file_owner_and_mode_0600_required"):
        keys.read_ring(path)


def test_insecure_directory_symlinks_hardlinks_and_existing_files_fail_closed(private):
    path = private / "key"
    keys.generate(path)
    original = path.read_bytes()
    with pytest.raises(FileExistsError):
        keys.generate(path)
    assert path.read_bytes() == original
    link = private / "link"
    link.symlink_to(path)
    with pytest.raises(keys.KeyFileError, match="without_symlinks"):
        keys.read_ring(link)
    os.link(path, private / "hardlink")
    with pytest.raises(keys.KeyFileError, match="without_hardlinks"):
        keys.read_ring(path)
    private.chmod(0o755)
    with pytest.raises(keys.KeyFileError, match="0700"):
        keys.generate(private / "other")


@pytest.mark.parametrize("directory", ["backups", "dumps", ".git"])
def test_key_cannot_be_placed_in_database_backup_directories(private, directory):
    target = private / directory
    target.mkdir(mode=0o700)
    with pytest.raises(keys.KeyFileError, match="database_backup_directory|git_checkout"):
        keys.generate(target / "key")


def test_key_cannot_be_placed_in_git_checkout(private):
    (private / ".git").write_text("gitdir: synthetic")
    with pytest.raises(keys.KeyFileError, match="git_checkout"):
        keys.generate(private / "key")


def test_mismatched_backup_same_file_and_rotation_limit_are_rejected(private):
    source, other = private / "key", private / "other"
    keys.generate(source)
    keys.generate(other)
    with pytest.raises(keys.KeyFileError, match="backup_mismatch"):
        keys.verify_backup(source, other)
    with pytest.raises(keys.KeyFileError, match="independent_copy_required"):
        keys.verify_backup(source, source)
    for index in range(3):
        target = private / str(index)
        keys.generate(target, source)
        source = target
    with pytest.raises(keys.KeyFileError, match="rotation_limit"):
        keys.generate(private / "too-many", source)


@pytest.mark.parametrize(
    "raw",
    [
        b"not-a-key",
        b"FUEL_CARD_PIN_KEYS=[]\n",
        b'FUEL_CARD_PIN_KEYS=["invalid"]\n',
        b"FUEL_CARD_PIN_KEYS=[1]\n",
        b"FUEL_CARD_PIN_KEYS={}",
        b'FUEL_CARD_PIN_KEYS=["private-synthetic-value"]\nX=1\n',
    ],
)
def test_malformed_input_is_rejected_without_echoing_secret(private, capsys, raw):
    path = private / "input"
    path.write_bytes(raw)
    path.chmod(0o600)
    assert keys.main(["copy", "--source", str(path), "--output", str(private / "out")]) == 1
    output = capsys.readouterr()
    assert json.loads(output.out)["code"] == "invalid_keyring"
    assert "private-synthetic-value" not in output.out + output.err
    assert not (private / "out").exists()


def test_concurrent_generations_never_overwrite_another_key(private):
    target = private / "active"

    def generate():
        try:
            keys.generate(target)
            return True
        except FileExistsError:
            return False

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: generate(), range(2)))
    assert sorted(results) == [False, True]
    assert len(keys.read_ring(target)) == 1
    assert not list(private.glob(".pin-stage-*"))


def test_duplicate_keys_are_rejected(private):
    value = keys.generate(private / "original")[0]
    raw = (keys.VARIABLE + json.dumps([value, value])).encode()
    with pytest.raises(keys.KeyFileError, match="invalid_keyring"):
        keys.decode_ring(raw)


@pytest.mark.parametrize("formatting", ["embedded-newline", "crlf"])
def test_valid_key_in_multiline_or_crlf_env_is_rejected(private, formatting):
    value = keys.generate(private / "original")[0]
    raw = (
        keys.VARIABLE + "[\n" + json.dumps(value) + "]"
        if formatting == "embedded-newline"
        else keys.VARIABLE + json.dumps([value]) + "\r\n"
    )
    with pytest.raises(keys.KeyFileError, match="invalid_keyring"):
        keys.decode_ring(raw.encode())


def test_failed_flush_does_not_publish_partial_key(private, monkeypatch):
    def fail(_):
        raise OSError("synthetic-failure")

    monkeypatch.setattr(keys.os, "fsync", fail)
    with pytest.raises(OSError):
        keys.generate(private / "active")
    assert not (private / "active").exists()
    assert not list(private.glob(".pin-stage-*"))


def test_preflight_refuses_old_release_and_requires_dedicated_compose_file(private):
    (private / "commit").write_text("a" * 40)
    with pytest.raises(keys.KeyFileError, match="release_revision_mismatch"):
        keys.release_ready(private, "b" * 40)
    with pytest.raises(keys.KeyFileError, match="fuel_module_not_deployed"):
        keys.release_ready(private, "a" * 40)
    for name in ("vault", "router", "models"):
        path = private / f"backend/app/modules/fuel_cards/{name}.py"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.touch()
    compose = private / "infra/deploy/compose.yml"
    compose.parent.mkdir(parents=True)
    compose.write_text("services: {}")
    with pytest.raises(keys.KeyFileError, match="dedicated_key_file_not_wired"):
        keys.release_ready(private, "a" * 40)
    compose.write_text("FLEET_FLOW_FUEL_PIN_ENV_FILE")
    assert keys.release_ready(private, "a" * 40)["status"] == "pass"
