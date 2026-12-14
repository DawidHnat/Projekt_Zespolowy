"""SCRUM-117: Verify scanned backend image artifact digest, CycloneDX SBOM, and provenance.

Note on trust boundary: verifying SHA256 hashes, tar config/manifest digests, CycloneDX SBOM,
and provenance JSON provides artifact integrity and internal consistency checks inside CI,
NOT cryptographic signature/attestation (e.g. cosign/Sigstore), which remains deferred until
external registry publication is approved.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import tarfile
from pathlib import Path

HEX64_RE = re.compile(r"^[0-9a-f]{64}$")
IMAGE_ID_RE = re.compile(r"^sha256:[0-9a-f]{64}$")
CYCLONEDX_SPEC_RE = re.compile(r"^\d+\.\d+(?:\.\d+)?$")


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def extract_tar_image_ids(tarball: Path) -> set[str]:
    """Compute verified image digests (`sha256:...`) from a docker-save or OCI tar.gz.

    Docker Engine classic stores the config blob digest as `{{.Id}}` (`manifest.json`),
    whereas Docker 26+ with containerd image store returns the OCI manifest/index digest
    recorded in `index.json`. Both are verified by hashing the actual blobs in the archive.
    """
    digests: set[str] = set()
    try:
        with tarfile.open(tarball, "r:gz") as archive:
            names = {
                member.name.lstrip("./"): member for member in archive.getmembers()
            }
            if "manifest.json" in names:
                manifest_raw = archive.extractfile(names["manifest.json"])
                if manifest_raw is None:
                    raise ValueError("Archive manifest.json is unreadable")
                manifest = json.loads(manifest_raw.read().decode("utf-8"))
                if (
                    not isinstance(manifest, list)
                    or not manifest
                    or not isinstance(manifest[0], dict)
                ):
                    raise ValueError("Archive manifest.json has invalid structure")
                config_name = str(manifest[0].get("Config", "")).lstrip("./")
                if not config_name or config_name not in names:
                    raise ValueError(f"Archive config blob missing: {config_name!r}")
                config_file = archive.extractfile(names[config_name])
                if config_file is None:
                    raise ValueError(f"Archive config blob unreadable: {config_name!r}")
                digests.add(f"sha256:{hashlib.sha256(config_file.read()).hexdigest()}")
            if "index.json" in names:
                index_raw = archive.extractfile(names["index.json"])
                if index_raw is None:
                    raise ValueError("OCI index.json is unreadable")
                index = json.loads(index_raw.read().decode("utf-8"))
                manifests = index.get("manifests") if isinstance(index, dict) else None
                if not isinstance(manifests, list) or not manifests:
                    raise ValueError("OCI index.json missing manifests")
                for desc in manifests:
                    if not isinstance(desc, dict):
                        continue
                    m_digest = str(desc.get("digest", ""))
                    if not IMAGE_ID_RE.match(m_digest):
                        raise ValueError(f"Invalid OCI manifest digest: {m_digest!r}")
                    m_blob = f"blobs/sha256/{m_digest.split(':', 1)[1]}"
                    if m_blob not in names:
                        raise ValueError(f"OCI manifest blob missing: {m_blob!r}")
                    m_file = archive.extractfile(names[m_blob])
                    if m_file is None:
                        raise ValueError(f"OCI manifest blob unreadable: {m_blob!r}")
                    m_bytes = m_file.read()
                    actual_m = f"sha256:{hashlib.sha256(m_bytes).hexdigest()}"
                    if actual_m != m_digest:
                        raise ValueError("OCI manifest blob digest mismatch")
                    digests.add(actual_m)
                    m_doc = json.loads(m_bytes.decode("utf-8"))
                    cfg_digest = str((m_doc.get("config") or {}).get("digest", ""))
                    if cfg_digest and IMAGE_ID_RE.match(cfg_digest):
                        cfg_blob = f"blobs/sha256/{cfg_digest.split(':', 1)[1]}"
                        if cfg_blob in names:
                            cfg_file = archive.extractfile(names[cfg_blob])
                            if cfg_file is not None:
                                actual_cfg = f"sha256:{hashlib.sha256(cfg_file.read()).hexdigest()}"
                                if actual_cfg != cfg_digest:
                                    raise ValueError("OCI config blob digest mismatch")
                                digests.add(actual_cfg)
            if not digests:
                raise ValueError(
                    "Archive does not contain Docker manifest.json or OCI index.json"
                )
            return digests
    except tarfile.TarError as exc:
        raise ValueError(f"Invalid gzipped tar archive: {exc}") from exc


def verify_artifact_dir(
    directory: Path, *, expected_sha: str | None = None
) -> dict[str, str]:
    """Validate image tarball digest, verified tar digests, CycloneDX SBOM, and provenance."""
    tarball = directory / "backend-image.tar.gz"
    sha_file = directory / "backend-image.sha256"
    id_file = directory / "backend-image-id"
    sbom_file = directory / "backend-image.sbom.json"
    prov_file = directory / "backend-image.provenance.json"

    for required in (tarball, sha_file, id_file, sbom_file, prov_file):
        if not required.is_file() or required.stat().st_size == 0:
            raise ValueError(f"Missing or empty artifact file: {required.name}")

    recorded_sha256 = sha_file.read_text(encoding="utf-8").strip()
    if not HEX64_RE.match(recorded_sha256):
        raise ValueError(
            f"Invalid SHA256 hex digest in backend-image.sha256: {recorded_sha256!r}"
        )
    actual_sha256 = sha256_file(tarball)
    if recorded_sha256 != actual_sha256:
        raise ValueError(
            f"Archive SHA256 mismatch: recorded={recorded_sha256} actual={actual_sha256}"
        )

    image_id = id_file.read_text(encoding="utf-8").strip()
    if not IMAGE_ID_RE.match(image_id):
        raise ValueError(
            f"Invalid image digest format in backend-image-id: {image_id!r}"
        )

    archive_image_ids = extract_tar_image_ids(tarball)
    if image_id not in archive_image_ids:
        raise ValueError(
            f"Archive digest mismatch: backend-image-id={image_id} tar={sorted(archive_image_ids)}"
        )

    provenance = json.loads(prov_file.read_text(encoding="utf-8"))
    if not isinstance(provenance, dict):
        raise TypeError("Provenance metadata must be a JSON object")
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
        raise TypeError("SBOM must be a JSON object")
    spec_version = sbom.get("specVersion")
    if (
        sbom.get("bomFormat") != "CycloneDX"
        or not isinstance(spec_version, str)
        or not CYCLONEDX_SPEC_RE.match(spec_version)
        or not isinstance(sbom.get("components"), list)
    ):
        raise ValueError("SBOM is not a valid CycloneDX document")
    metadata = sbom.get("metadata")
    if not isinstance(metadata, dict):
        raise TypeError("SBOM missing metadata object")

    return {
        "image_id": image_id,
        "archive_sha256": actual_sha256,
        "commit": str(provenance.get("commit", "")),
        "sbom_spec": spec_version,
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
    except (OSError, TypeError, ValueError, json.JSONDecodeError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    print(f"OK: verified image artifact {summary}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
