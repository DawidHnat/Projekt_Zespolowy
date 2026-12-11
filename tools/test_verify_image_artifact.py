"""Unit tests for tools/verify_image_artifact.py (SCRUM-117)."""

import hashlib
import io
import json
import tarfile
import tempfile
import unittest
from pathlib import Path

from verify_image_artifact import verify_artifact_dir


def _build_docker_save_tar(tar_path: Path, config_payload: bytes) -> str:
    """Create a minimal docker-save tar.gz and return its actual sha256 image ID."""
    cfg_hex = hashlib.sha256(config_payload).hexdigest()
    cfg_name = f"blobs/sha256/{cfg_hex}"
    manifest_bytes = json.dumps(
        [{"Config": cfg_name, "RepoTags": ["fleet-flow-api:ci"], "Layers": []}]
    ).encode("utf-8")
    with tarfile.open(tar_path, "w:gz") as archive:
        for name, data in (
            (cfg_name, config_payload),
            ("manifest.json", manifest_bytes),
        ):
            info = tarfile.TarInfo(name=name)
            info.size = len(data)
            archive.addfile(info, io.BytesIO(data))
    return f"sha256:{cfg_hex}"


class VerifyImageArtifactTests(unittest.TestCase):
    def _make_bundle(
        self,
        root: Path,
        *,
        commit: str = "abc1234def5678",
        override_image_id: str | None = None,
    ) -> None:
        tarball = root / "backend-image.tar.gz"
        actual_image_id = _build_docker_save_tar(
            tarball, b'{"architecture":"amd64","os":"linux"}'
        )
        image_id = override_image_id or actual_image_id
        digest = hashlib.sha256(tarball.read_bytes()).hexdigest()
        (root / "backend-image.sha256").write_text(digest + "\n", encoding="utf-8")
        (root / "backend-image-id").write_text(image_id + "\n", encoding="utf-8")
        (root / "backend-image.sbom.json").write_text(
            json.dumps(
                {
                    "bomFormat": "CycloneDX",
                    "specVersion": "1.5",
                    "metadata": {"component": {"name": "fleet-flow-api"}},
                    "components": [],
                }
            ),
            encoding="utf-8",
        )
        (root / "backend-image.provenance.json").write_text(
            json.dumps(
                {
                    "commit": commit,
                    "run": "12345",
                    "image_id": image_id,
                    "archive_sha256": digest,
                }
            ),
            encoding="utf-8",
        )

    def test_valid_bundle_passes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._make_bundle(root)
            summary = verify_artifact_dir(root, expected_sha="abc1234def5678")
            self.assertEqual(summary["commit"], "abc1234def5678")
            self.assertEqual(summary["sbom_spec"], "1.5")

    def test_forged_image_id_mismatching_tar_config_fails(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._make_bundle(root, override_image_id="sha256:" + ("b" * 64))
            with self.assertRaises(ValueError):
                verify_artifact_dir(root, expected_sha="abc1234def5678")

    def test_tampered_tarball_fails(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._make_bundle(root)
            (root / "backend-image.tar.gz").write_bytes(b"tampered")
            with self.assertRaises(ValueError):
                verify_artifact_dir(root, expected_sha="abc1234def5678")

    def test_wrong_commit_fails(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._make_bundle(root)
            with self.assertRaises(ValueError):
                verify_artifact_dir(root, expected_sha="other-sha")

    def test_invalid_sbom_spec_version_fails(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._make_bundle(root)
            (root / "backend-image.sbom.json").write_text(
                json.dumps(
                    {
                        "bomFormat": "CycloneDX",
                        "specVersion": "invalid",
                        "metadata": {},
                        "components": [],
                    }
                ),
                encoding="utf-8",
            )
            with self.assertRaises(ValueError):
                verify_artifact_dir(root)

    def test_malformed_image_id_format_fails(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._make_bundle(root, override_image_id="sha256:not-64-hex")
            with self.assertRaises(ValueError):
                verify_artifact_dir(root)


if __name__ == "__main__":
    unittest.main()
