"""SCRUM-84: cross-platform unit tests for uploads archiving, manifest integrity, and retention."""

from __future__ import annotations

import importlib.util
import io
import sys
import tarfile
import types
from pathlib import Path

import pytest


def _load_backup_module():
    # Allow importing pure-Python archive/manifest helpers on Windows where fcntl is absent.
    injected_fcntl = False
    if "fcntl" not in sys.modules and sys.platform == "win32":
        stub = types.ModuleType("fcntl")
        stub.LOCK_EX = 2
        stub.LOCK_NB = 4
        stub.flock = lambda *_a, **_kw: None
        sys.modules["fcntl"] = stub
        injected_fcntl = True
    try:
        spec = importlib.util.spec_from_file_location(
            "backup_uploads_helper",
            Path(__file__).resolve().parents[2] / "infra/backup/backup.py",
        )
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module
    finally:
        if injected_fcntl:
            sys.modules.pop("fcntl", None)


backup = _load_backup_module()


def test_uploads_archive_verify_extract_and_attachment_consistency(tmp_path):
    uploads = tmp_path / "uploads"
    (uploads / "vehicles" / "v1").mkdir(parents=True)
    doc = uploads / "vehicles" / "v1" / "oc-2026.pdf"
    photo = uploads / "vehicles" / "v1" / "photo.webp"
    doc.write_bytes(b"%PDF-1.4 synthetic-document")
    photo.write_bytes(b"RIFFsynthetic-webp")

    archive_path = tmp_path / "uploads.tar.gz"
    sha, files = backup.archive_uploads(uploads, archive_path)
    assert len(sha) == 64
    assert set(files.keys()) == {"vehicles/v1/oc-2026.pdf", "vehicles/v1/photo.webp"}

    restored_dir = tmp_path / "restored"
    restored = backup.verify_and_extract_uploads(archive_path, sha, files, restored_dir)
    assert restored == set(files.keys())
    assert (restored_dir / "vehicles/v1/oc-2026.pdf").read_bytes() == b"%PDF-1.4 synthetic-document"

    # Matching DB storage keys pass; missing DB attachment key fails closed.
    backup.verify_attachment_consistency(
        ["vehicles/v1/oc-2026.pdf", "vehicles/v1/photo.webp"], restored
    )
    with pytest.raises(backup.BackupError, match="uploads_attachment_missing"):
        backup.verify_attachment_consistency(["vehicles/v1/missing.pdf"], restored)

    # Corrupted archive digest fails closed.
    with pytest.raises(backup.BackupError, match="uploads_checksum_mismatch"):
        backup.verify_and_extract_uploads(archive_path, "0" * 64, files, tmp_path / "bad")


def test_uploads_extract_rejects_path_traversal(tmp_path):
    evil_tar = tmp_path / "evil.tar.gz"
    payload = b"evil"
    with tarfile.open(evil_tar, "w:gz") as archive:
        info = tarfile.TarInfo(name="../escape.txt")
        info.size = len(payload)
        archive.addfile(info, io.BytesIO(payload))
    sha = backup.digest(evil_tar)
    with pytest.raises(backup.BackupError, match="uploads_unsafe_member"):
        backup.verify_and_extract_uploads(
            evil_tar, sha, {"../escape.txt": "0" * 64}, tmp_path / "d"
        )


def test_retention_counts_defaults_and_bounds(monkeypatch):
    monkeypatch.delenv("BACKUP_KEEP_DAILY", raising=False)
    monkeypatch.delenv("BACKUP_KEEP_WEEKLY", raising=False)
    monkeypatch.delenv("BACKUP_KEEP_MONTHLY", raising=False)
    assert backup.retention_counts() == (7, 4, 6)

    monkeypatch.setenv("BACKUP_KEEP_DAILY", "14")
    monkeypatch.setenv("BACKUP_KEEP_WEEKLY", "2")
    monkeypatch.setenv("BACKUP_KEEP_MONTHLY", "3")
    assert backup.retention_counts() == (14, 2, 3)

    monkeypatch.setenv("BACKUP_KEEP_DAILY", "0")
    with pytest.raises(backup.BackupError, match="invalid_retention"):
        backup.retention_counts()
