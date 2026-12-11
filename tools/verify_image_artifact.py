"""SCRUM-117: Verify scanned backend image artifact digest, CycloneDX SBOM, and provenance."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def verify_artifact_dir(
    directory: Path, *, expected_sha: str | None = None
) -> dict[str, str]:
    """Validate image tarball digest, image ID, CycloneDX SBOM, and provenance metadata."""
    tarball = directory / "backend-image.tar.gz"
    sha_file = directory / "backend-image.sha256"
    id_file = directory / "backend-image-id"
    sbom_file = directory / "backend-image.sbom.json"
    prov_file = directory / "backend-image.provenance.json"

    for required in (tarball, sha_file, id_file, sbom_file, prov_file):
        if not required.is_file() or required.stat().st_size == 0:
            raise ValueError(f"Missing or empty artifact file: {required.name}")

    recorded_sha256 = sha_file.read_text(encoding="utf-8").strip()
    actual_sha256 = sha256_file(tarball)
    if recorded_sha256 != actual_sha256:
        raise ValueError(
            f"Archive SHA256 mismatch: recorded={recorded_sha256} actual={actual_sha256}"
        )

    image_id = id_file.read_text(encoding="utf-8").strip()
    if re.fullmatch(r"sha256:[0-9a-f]{64}", image_id) is None:
        raise ValueError(
            f"Invalid image digest format in backend-image-id: {image_id!r}"
        )

    provenance = json.loads(prov_file.read_text(encoding="utf-8"))
    if not isinstance(provenance, dict):
        raise ValueError("Provenance must be a JSON object")
    if provenance.get("archive_sha256") != actual_sha256:
        raise ValueError("Provenance archive_sha256 does not match tarball digest")
    if provenance.get("image_id") != image_id:
        raise ValueError("Provenance image_id does not match backend-image-id")
    if expected_sha and provenance.get("commit") != expected_sha:
        raise ValueError(
            f"Provenance commit mismatch: expected={expected_sha} got={provenance.get('commit')}"
        )

    sbom = json.loads(sbom_file.read_text(encoding="utf-8"))
    if not isinstance(sbom, dict):
        raise ValueError("SBOM must be a JSON object")
    if sbom.get("bomFormat") != "CycloneDX" or not sbom.get("specVersion"):
        raise ValueError("SBOM is not a valid CycloneDX document")

    return {
        "image_id": image_id,
        "archive_sha256": actual_sha256,
        "commit": str(provenance.get("commit", "")),
        "sbom_spec": str(sbom.get("specVersion", "")),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Verify CI backend image digest, SBOM & provenance"
    )
    parser.add_argument("--dir", type=Path, required=True)
    parser.add_argument("--sha", default=None)
    args = parser.parse_args(argv)
    try:
        summary = verify_artifact_dir(args.dir, expected_sha=args.sha)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    print(f"OK: verified image artifact {summary}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
