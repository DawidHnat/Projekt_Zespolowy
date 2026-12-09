"""Exercise the actual release loader with synthetic files and a Docker stub."""

import hashlib
import os
from pathlib import Path
import subprocess
import tempfile
import unittest


SCRIPT = Path(__file__).resolve().parents[1] / "infra/deploy/load_backend_image.sh"
REVISION = "a" * 40
IMAGE = "sha256:" + "b" * 64


class LoadBackendImageTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        root = Path(directory.name)
        self.release = root / "release"
        self.release.mkdir()
        self.archive = self.release / "backend-image.tar.gz"
        self.archive.write_bytes(b"synthetic archive bytes")
        self.checksum = self.release / "backend-image.sha256"
        self.checksum.write_text(hashlib.sha256(self.archive.read_bytes()).hexdigest() + "\n")
        self.image_id = self.release / "backend-image-id"
        self.image_id.write_text(IMAGE + "\n")
        self.calls = root / "docker-calls"
        bin_dir = root / "bin"
        bin_dir.mkdir()
        docker = bin_dir / "docker"
        docker.write_text(
            '#!/bin/sh\n'
            'printf "%s\\n" "$*" >> "$STUB_CALLS"\n'
            'case "$1" in\n'
            '  load) exit 0 ;;\n'
            '  image) printf "%s\\n" "$STUB_IMAGE" ;;\n'
            '  *) exit 99 ;;\n'
            'esac\n'
        )
        docker.chmod(0o700)
        self.env = {
            **os.environ,
            "PATH": str(bin_dir) + os.pathsep + os.environ["PATH"],
            "STUB_CALLS": str(self.calls),
            "STUB_IMAGE": IMAGE,
        }

    def run_loader(self, revision=REVISION):
        return subprocess.run(
            ["bash", str(SCRIPT), str(self.release), revision],
            env=self.env,
            capture_output=True,
            text=True,
            check=False,
            timeout=10,
        )

    def assert_no_docker(self):
        self.assertFalse(self.calls.exists(), "Invalid release must not reach Docker")

    def test_matching_archive_and_image_are_accepted(self):
        result = self.run_loader()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), IMAGE)
        self.assertEqual(
            self.calls.read_text().splitlines(),
            [
                f"load --input {self.archive}",
                "image inspect --format {{.Id}} fleet-flow-api:" + REVISION,
            ],
        )

    def test_modified_archive_is_rejected_before_loading(self):
        self.archive.write_bytes(b"modified synthetic archive")
        result = self.run_loader()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("archive checksum mismatch", result.stderr)
        self.assert_no_docker()

    def test_wrong_loaded_image_is_rejected(self):
        self.env["STUB_IMAGE"] = "sha256:" + "c" * 64
        result = self.run_loader()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("image ID does not match", result.stderr)
        self.assertEqual(len(self.calls.read_text().splitlines()), 2)
        self.assertEqual(result.stdout, "")

    def test_missing_checksum_is_rejected_before_loading(self):
        self.checksum.unlink()
        self.assertNotEqual(self.run_loader().returncode, 0)
        self.assert_no_docker()

    def test_malformed_image_id_is_rejected_before_loading(self):
        self.image_id.write_text("invalid\n")
        self.assertNotEqual(self.run_loader().returncode, 0)
        self.assert_no_docker()

    def test_symlink_sidecar_is_rejected_before_loading(self):
        target = self.release / "checksum-copy"
        self.checksum.rename(target)
        self.checksum.symlink_to(target)
        self.assertNotEqual(self.run_loader().returncode, 0)
        self.assert_no_docker()

    def test_invalid_revision_is_rejected_before_loading(self):
        self.assertNotEqual(self.run_loader("invalid").returncode, 0)
        self.assert_no_docker()


if __name__ == "__main__":
    unittest.main()
