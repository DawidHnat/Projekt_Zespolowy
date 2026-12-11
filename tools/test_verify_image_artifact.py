"""Unit tests for tools/verify_image_artifact.py (SCRUM-117)."""

import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from verify_image_artifact import verify_artifact_dir


class VerifyImageArtifactTests(unittest.TestCase):
    def _make_bundle(self, root: Path, *, commit: str = "abc1234def5678") -> None:
        tarball = root / "backend-image.tar.gz"
        tarball.write_bytes(b"synthetic-tar-payload")
        digest = hashlib.sha256(b"synthetic-tar-payload").hexdigest()
        image_id = "sha256:" + ("a" * 64)
        (root / "backend-image.sha256").write_text(digest + "\n", encoding="utf-8")
        (root / "backend-image-id").write_text(image_id + "\n", encoding="utf-8")
        (root / "backend-image.sbom.json").write_text(
            json.dumps(
                {"bomFormat": "CycloneDX", "specVersion": "1.5", "components": []}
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

    def test_invalid_image_digest_fails_even_with_matching_provenance(self) -> None:
        for image_id in (
            "sha256:" + "a" * 63,
            "sha256:" + "a" * 65,
            "sha256:" + "z" * 64,
            "sha256:" + "A" * 64,
        ):
            with self.subTest(image_id=image_id), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                self._make_bundle(root)
                (root / "backend-image-id").write_text(image_id + "\n", encoding="utf-8")
                provenance_file = root / "backend-image.provenance.json"
                provenance = json.loads(provenance_file.read_text(encoding="utf-8"))
                provenance["image_id"] = image_id
                provenance_file.write_text(json.dumps(provenance), encoding="utf-8")
                with self.assertRaisesRegex(ValueError, "Invalid image digest"):
                    verify_artifact_dir(root)

    def test_non_object_metadata_fails(self) -> None:
        for filename in ("backend-image.sbom.json", "backend-image.provenance.json"):
            with self.subTest(filename=filename), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                self._make_bundle(root)
                (root / filename).write_text("[]", encoding="utf-8")
                with self.assertRaises(ValueError):
                    verify_artifact_dir(root)

    def test_invalid_sbom_fails(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._make_bundle(root)
            (root / "backend-image.sbom.json").write_text("{}", encoding="utf-8")
            with self.assertRaises(ValueError):
                verify_artifact_dir(root)


if __name__ == "__main__":
    unittest.main()
