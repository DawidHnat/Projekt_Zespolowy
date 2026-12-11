"""Private vehicle documents and shared photo storage, validation, and quarantine (SCRUM-58).

All files live outside any public webroot under random UUID storage keys:
- `quarantine/<storage_key>` before positive malware scan verdict,
- `clean/<storage_key>` exclusively after `scan_status == "clean"`.
Any non-clean status (`quarantined`, `scanner_unavailable`, `rejected`) is fail-closed
and never served to callers. Never log file contents or raw client paths.
"""

from __future__ import annotations

import email.policy
import hashlib
import io
import os
import re
import tarfile
import warnings
import zlib
from dataclasses import dataclass
from datetime import UTC, datetime
from email.parser import BytesParser
from pathlib import Path
from typing import Protocol
from uuid import UUID, uuid4

from fastapi import Request
from sqlalchemy import CheckConstraint, DateTime, ForeignKey, ForeignKeyConstraint, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.errors import ApiError
from app.core.models import Base

DOCUMENT_KINDS = ("inspection", "insurance")
# SCRUM-92: invoices and documents of a maintenance entry use the same private store.
ALL_ATTACHMENT_KINDS = ("inspection", "insurance", "vehicle_photo", "service_document")
SCAN_STATUSES = ("quarantined", "clean", "rejected", "scanner_unavailable")

DOCUMENT_MIMES = {
    ".pdf": "application/pdf",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
}
PHOTO_MIMES = {
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".webp": "image/webp",
}

DANGEROUS_PDF_TOKENS = (
    b"/js",
    b"/javascript",
    b"/launch",
    b"/embeddedfile",
    b"/embeddedfiles",
    b"/openaction",
    b"/aa",
    b"/richmedia",
    b"/xfa",
    b"/submitform",
    b"/importdata",
    b"javascript:",
)
DANGEROUS_PDF_KEYS = frozenset(
    {
        "/JS",
        "/JavaScript",
        "/Launch",
        "/EmbeddedFile",
        "/EmbeddedFiles",
        "/OpenAction",
        "/AA",
        "/RichMedia",
        "/XFA",
        "/SubmitForm",
        "/ImportData",
    }
)
MAX_PDF_PAGES = 100
MAX_IMAGE_EDGE_PX = 10000
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"


class VehicleAttachment(Base):
    __tablename__ = "vehicle_attachments"
    __table_args__ = (
        CheckConstraint(
            "kind IN ('inspection', 'insurance', 'vehicle_photo', 'service_document')",
            name="ck_vehicle_attachments_kind",
        ),
        CheckConstraint(
            "scan_status IN ('quarantined', 'clean', 'rejected', 'scanner_unavailable')",
            name="ck_vehicle_attachments_scan_status",
        ),
        CheckConstraint(
            "size_bytes > 0 AND size_bytes <= 52428800",
            name="ck_vehicle_attachments_size",
        ),
        CheckConstraint("version >= 1", name="ck_vehicle_attachments_version"),
        # SCRUM-92: a service document always belongs to an entry of the same vehicle.
        CheckConstraint(
            "(kind = 'service_document') = (maintenance_entry_id IS NOT NULL)",
            name="ck_vehicle_attachments_service_entry",
        ),
        ForeignKeyConstraint(
            ["maintenance_entry_id", "vehicle_id"],
            ["maintenance_entries.id", "maintenance_entries.vehicle_id"],
            name="fk_vehicle_attachments_maintenance_entry",
            onupdate="CASCADE",
        ),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    vehicle_id: Mapped[UUID] = mapped_column(ForeignKey("vehicles.id"), index=True)
    kind: Mapped[str] = mapped_column(String(30))
    # SCRUM-92: set only for kind 'service_document'.
    maintenance_entry_id: Mapped[UUID | None] = mapped_column(index=True)
    original_name: Mapped[str] = mapped_column(String(120))
    mime_type: Mapped[str] = mapped_column(String(50))
    size_bytes: Mapped[int] = mapped_column(Integer)
    sha256: Mapped[str] = mapped_column(String(64))
    storage_key: Mapped[str | None] = mapped_column(String(80), unique=True)
    scan_status: Mapped[str] = mapped_column(String(30), default="quarantined")
    scan_code: Mapped[str | None] = mapped_column(String(60))
    width_px: Mapped[int | None] = mapped_column(Integer)
    height_px: Mapped[int | None] = mapped_column(Integer)
    version: Mapped[int] = mapped_column(Integer, default=1, server_default="1")
    uploaded_by: Mapped[UUID | None] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


@dataclass(frozen=True)
class ScanVerdict:
    status: str  # "clean" | "quarantined" | "rejected" | "scanner_unavailable"
    code: str | None = None


class MalwareScanner(Protocol):
    def scan(self, path: Path, *, mime_type: str) -> ScanVerdict: ...


class UnconfiguredMalwareScanner:
    """Default fail-closed scanner until owner approves production scanner and cost."""

    def scan(self, path: Path, *, mime_type: str) -> ScanVerdict:
        return ScanVerdict(status="scanner_unavailable", code="SCANNER_NOT_CONFIGURED")


class SyntheticMalwareScanner:
    """Deterministic synthetic scanner for automated tests and QA (never uses real malware)."""

    MALWARE_MARKER = b"FLEET-FLOW-SYNTHETIC-MALWARE-SAMPLE"
    QUARANTINE_MARKER = b"FLEET-FLOW-SYNTHETIC-QUARANTINE-PENDING"
    ERROR_MARKER = b"FLEET-FLOW-SYNTHETIC-SCANNER-FAILURE"

    def scan(self, path: Path, *, mime_type: str) -> ScanVerdict:
        data = path.read_bytes()
        if self.ERROR_MARKER in data:
            raise RuntimeError("Synthetic scanner failure")
        if self.MALWARE_MARKER in data:
            return ScanVerdict(status="rejected", code="MALWARE_DETECTED")
        if self.QUARANTINE_MARKER in data:
            return ScanVerdict(status="quarantined", code="SCAN_PENDING")
        return ScanVerdict(status="clean", code=None)


@dataclass(frozen=True)
class ValidatedUpload:
    safe_name: str
    mime_type: str
    payload: bytes
    sha256: str
    width_px: int | None
    height_px: int | None


def sanitize_filename(raw_name: str | None, *, allowed_exts: dict[str, str]) -> tuple[str, str]:
    if not isinstance(raw_name, str):
        raise ApiError(422, "INVALID_FILENAME", "Podaj poprawną nazwę pliku")
    trimmed = raw_name.strip()
    if (
        not trimmed
        or len(trimmed) > 120
        or "/" in trimmed
        or "\\" in trimmed
        or ".." in trimmed
        or trimmed.startswith(".")
        or any(ord(ch) < 32 or 0xD800 <= ord(ch) <= 0xDFFF for ch in trimmed)
    ):
        raise ApiError(422, "INVALID_FILENAME", "Niedozwolona nazwa lub ścieżka pliku")
    stem, dot, ext = trimmed.rpartition(".")
    if not dot or not stem.strip():
        raise ApiError(422, "INVALID_FILE_FORMAT", "Plik musi posiadać dozwolone rozszerzenie")
    lower_ext = "." + ext.lower()
    expected_mime = allowed_exts.get(lower_ext)
    if expected_mime is None:
        raise ApiError(422, "INVALID_FILE_FORMAT", "Niedozwolony format pliku")
    safe_stem = re.sub(r"[^\w\-.ąćęłńóśźżĄĆĘŁŃÓŚŹŻ ]+", "_", stem).strip(" ._")[:95]
    if not safe_stem:
        safe_stem = "dokument"
    canonical_ext = ".jpg" if lower_ext == ".jpeg" else lower_ext
    return f"{safe_stem}{canonical_ext}", expected_mime


def _normalize_declared_mime(content_type: str | None) -> str | None:
    if not content_type:
        return None
    media = content_type.split(";", 1)[0].strip().lower()
    if media in ("", "application/octet-stream"):
        return None
    if media == "image/jpg":
        return "image/jpeg"
    return media


async def read_bounded_upload(
    request: Request, *, max_bytes: int
) -> tuple[str | None, str | None, bytes, dict[str, str]]:
    content_type = request.headers.get("content-type", "")
    media_type = content_type.split(";", 1)[0].strip().lower()
    stream_cap = max_bytes + (32768 if media_type == "multipart/form-data" else 0)
    chunks: list[bytes] = []
    total = 0
    async for chunk in request.stream():
        total += len(chunk)
        if total > stream_cap:
            raise ApiError(413, "FILE_TOO_LARGE", "Plik przekracza maksymalny dozwolony rozmiar")
        chunks.append(chunk)
    raw_body = b"".join(chunks)
    if not raw_body:
        raise ApiError(422, "EMPTY_FILE", "Przesłany plik jest pusty")

    if media_type == "multipart/form-data":
        header_bytes = f"Content-Type: {content_type}\r\nMIME-Version: 1.0\r\n\r\n".encode(
            "latin-1", errors="ignore"
        )
        msg = BytesParser(policy=email.policy.HTTP).parsebytes(header_bytes + raw_body)
        if not msg.is_multipart():
            raise ApiError(422, "VALIDATION_ERROR", "Niepoprawne żądanie multipart")
        fields: dict[str, str] = {}
        file_payload: bytes | None = None
        filename: str | None = None
        part_mime: str | None = None
        for part in msg.iter_parts():
            if part.get_content_disposition() != "form-data":
                continue
            field_name = part.get_param("name", header="content-disposition")
            part_filename = part.get_filename()
            payload = part.get_payload(decode=True) or b""
            if part_filename is not None or field_name == "file":
                if file_payload is not None:
                    raise ApiError(422, "VALIDATION_ERROR", "Prześlij pojedynczy plik w żądaniu")
                file_payload = payload
                filename = part_filename
                part_mime = part.get_content_type()
            elif isinstance(field_name, str) and len(payload) <= 200:
                fields[field_name] = payload.decode("utf-8", errors="replace").strip()
        if file_payload is None:
            raise ApiError(422, "EMPTY_FILE", "Brak pliku w żądaniu")
        if len(file_payload) == 0:
            raise ApiError(422, "EMPTY_FILE", "Przesłany plik jest pusty")
        if len(file_payload) > max_bytes:
            raise ApiError(413, "FILE_TOO_LARGE", "Plik przekracza maksymalny dozwolony rozmiar")
        return filename, part_mime, file_payload, fields

    if len(raw_body) > max_bytes:
        raise ApiError(413, "FILE_TOO_LARGE", "Plik przekracza maksymalny dozwolony rozmiar")
    filename = request.headers.get("x-upload-filename")
    return filename, media_type or None, raw_body, {}


_BINARY_MEDIA_STREAM_MARKERS = (
    b"/subtype /image",
    b"/subtype/image",
    b"/dctdecode",
    b"/jpxdecode",
    b"/jbig2decode",
    b"/ccittfaxdecode",
    b"/length1",
)
_STREAM_KEYWORD_RE = re.compile(rb"(?:^|[\s>])stream(?:\r\n|\n|\r)")


def _check_pdf_streams_and_tokens(data: bytes, *, max_bytes: int) -> None:
    structural_parts: list[bytes] = []
    stream_total = 0
    stream_limit = max(max_bytes * 4, 40 * 1024 * 1024)
    pos = 0
    while True:
        match = _STREAM_KEYWORD_RE.search(data, pos)
        if match is None:
            structural_parts.append(data[pos:])
            break
        start = match.start()
        after = match.end()
        structural_parts.append(data[pos:after])
        end = data.find(b"endstream", after)
        if end < 0:
            raise ApiError(422, "INVALID_FILE_FORMAT", "Uszkodzony strumień PDF")
        header_window = data[max(pos, start - 1024) : after].lower()
        is_binary_media = any(marker in header_window for marker in _BINARY_MEDIA_STREAM_MARKERS)
        chunk = data[after:end].rstrip(b"\r\n")
        if chunk.startswith(b"\x78"):
            try:
                decomp = zlib.decompressobj()
                out = decomp.decompress(chunk, max_length=stream_limit - stream_total + 1)
                stream_total += len(out)
                if stream_total > stream_limit or decomp.unconsumed_tail:
                    raise ApiError(
                        422,
                        "UNSAFE_FILE_CONTENT",
                        "Zdekompresowany strumień PDF przekracza dozwolony limit",
                    )
                if not is_binary_media and any(tok in out.lower() for tok in DANGEROUS_PDF_TOKENS):
                    raise ApiError(
                        422,
                        "UNSAFE_FILE_CONTENT",
                        "Dokument PDF zawiera niedozwoloną aktywną zawartość",
                    )
            except zlib.error:
                pass
        pos = end + 9

    structural_bytes = b"\n".join(structural_parts)
    lowered = re.sub(
        rb"#([0-9A-Fa-f]{2})", lambda m: bytes([int(m.group(1), 16)]), structural_bytes
    ).lower()
    for token in DANGEROUS_PDF_TOKENS:
        if token in lowered:
            raise ApiError(
                422, "UNSAFE_FILE_CONTENT", "Dokument PDF zawiera niedozwoloną aktywną zawartość"
            )


def _walk_pdf_object_safety(obj, visited: set[int]) -> None:
    from pypdf.generic import ArrayObject, DictionaryObject, IndirectObject

    if isinstance(obj, IndirectObject):
        key = (obj.idnum, obj.generation)
        oid = hash(key)
        if oid in visited:
            return
        visited.add(oid)
        try:
            resolved = obj.get_object()
        except Exception as exc:  # noqa: BLE001
            raise ApiError(422, "INVALID_FILE_FORMAT", "Uszkodzony obiekt PDF") from exc
        _walk_pdf_object_safety(resolved, visited)
        return
    if isinstance(obj, DictionaryObject):
        for raw_key, value in obj.items():
            key_str = str(raw_key)
            if key_str in DANGEROUS_PDF_KEYS:
                raise ApiError(
                    422,
                    "UNSAFE_FILE_CONTENT",
                    "Dokument PDF zawiera niedozwoloną aktywną zawartość",
                )
            if key_str == "/URI" and "javascript:" in str(value).lower():
                raise ApiError(
                    422,
                    "UNSAFE_FILE_CONTENT",
                    "Dokument PDF zawiera niedozwoloną aktywną zawartość",
                )
            _walk_pdf_object_safety(value, visited)
        return
    if isinstance(obj, ArrayObject):
        for item in obj:
            _walk_pdf_object_safety(item, visited)


def _validate_and_sanitize_pdf(data: bytes, *, max_bytes: int) -> bytes:
    from pypdf import PdfReader, PdfWriter

    if not (data.startswith(b"%PDF-1.") or data.startswith(b"%PDF-2.")):
        raise ApiError(422, "INVALID_FILE_FORMAT", "Plik nie jest poprawnym dokumentem PDF")
    eof_idx = data.rfind(b"%%EOF")
    if eof_idx < 0 or len(data) - eof_idx > 1024:
        raise ApiError(422, "INVALID_FILE_FORMAT", "Uszkodzona struktura dokumentu PDF")
    _check_pdf_streams_and_tokens(data, max_bytes=max_bytes)

    try:
        reader = PdfReader(io.BytesIO(data), strict=True)
        if reader.is_encrypted:
            raise ApiError(
                422, "UNSAFE_FILE_CONTENT", "Zaszyfrowane dokumenty PDF nie są obsługiwane"
            )
        page_count = len(reader.pages)
        if page_count < 1 or page_count > MAX_PDF_PAGES:
            raise ApiError(
                422,
                "INVALID_FILE_FORMAT",
                f"Dokument PDF musi zawierać od 1 do {MAX_PDF_PAGES} stron",
            )
        visited: set[int] = set()
        _walk_pdf_object_safety(reader.trailer.get("/Root"), visited)
        writer = PdfWriter()
        for page in reader.pages:
            _walk_pdf_object_safety(page, visited)
            writer.add_page(page)
        output = io.BytesIO()
        writer.write(output)
    except ApiError:
        raise
    except Exception as exc:  # noqa: BLE001 - malformed PDF input is rejected as 422.
        raise ApiError(
            422, "INVALID_FILE_FORMAT", "Niepoprawny lub uszkodzony dokument PDF"
        ) from exc

    sanitized = output.getvalue()
    if len(sanitized) > max_bytes:
        raise ApiError(413, "FILE_TOO_LARGE", "Plik przekracza maksymalny dozwolony rozmiar")
    return sanitized


def _validate_and_reencode_image(
    data: bytes, *, expected_mime: str, max_pixels: int, max_edge: int | None
) -> tuple[bytes, int, int]:
    from PIL import Image, ImageOps

    pillow_format = {
        "image/png": "PNG",
        "image/jpeg": "JPEG",
        "image/webp": "WEBP",
    }[expected_mime]

    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(io.BytesIO(data), formats=[pillow_format]) as source:
                width, height = source.size
                if (
                    width <= 0
                    or height <= 0
                    or width > MAX_IMAGE_EDGE_PX
                    or height > MAX_IMAGE_EDGE_PX
                    or width * height > max_pixels
                ):
                    raise ApiError(
                        422,
                        "IMAGE_DIMENSIONS_EXCEEDED",
                        "Wymiary obrazu przekraczają dozwolony limit",
                    )
                source.load()
                transposed = ImageOps.exif_transpose(source)
                width, height = transposed.size
                if (
                    width <= 0
                    or height <= 0
                    or width > MAX_IMAGE_EDGE_PX
                    or height > MAX_IMAGE_EDGE_PX
                    or width * height > max_pixels
                ):
                    raise ApiError(
                        422,
                        "IMAGE_DIMENSIONS_EXCEEDED",
                        "Wymiary obrazu przekraczają dozwolony limit",
                    )
                if max_edge is not None and max(width, height) > max_edge:
                    scale = max_edge / float(max(width, height))
                    new_w = max(1, int(round(width * scale)))
                    new_h = max(1, int(round(height * scale)))
                    transposed = transposed.resize((new_w, new_h), Image.Resampling.LANCZOS)
                    width, height = new_w, new_h
                has_alpha = "A" in transposed.getbands() and pillow_format in ("PNG", "WEBP")
                frame = transposed.convert("RGBA" if has_alpha else "RGB")
                frame.info.clear()
    except ApiError:
        raise
    except Exception as exc:  # noqa: BLE001 - untrusted image decoder failures return 422.
        raise ApiError(
            422, "INVALID_FILE_FORMAT", "Niepoprawny lub uszkodzony plik obrazu"
        ) from exc

    output = io.BytesIO()
    if pillow_format == "PNG":
        frame.save(output, format="PNG", optimize=True)
    elif pillow_format == "JPEG":
        frame.save(output, format="JPEG", quality=88)
    else:
        frame.save(output, format="WEBP", quality=85, method=4)
    return output.getvalue(), width, height


def validate_and_prepare_upload(
    *,
    kind: str,
    raw_filename: str | None,
    declared_mime: str | None,
    raw_bytes: bytes,
    max_bytes: int,
    max_pixels: int,
    photo_max_edge_px: int,
) -> ValidatedUpload:
    if kind not in ALL_ATTACHMENT_KINDS:
        raise ApiError(422, "VALIDATION_ERROR", "Nieznany rodzaj załącznika")
    allowed_exts = PHOTO_MIMES if kind == "vehicle_photo" else DOCUMENT_MIMES
    safe_name, expected_mime = sanitize_filename(raw_filename, allowed_exts=allowed_exts)
    normalized_declared = _normalize_declared_mime(declared_mime)
    if normalized_declared is not None and normalized_declared != expected_mime:
        raise ApiError(
            422, "INVALID_FILE_FORMAT", "Deklarowany typ MIME nie zgadza się z rozszerzeniem pliku"
        )
    if len(raw_bytes) == 0:
        raise ApiError(422, "EMPTY_FILE", "Przesłany plik jest pusty")
    if len(raw_bytes) > max_bytes:
        raise ApiError(413, "FILE_TOO_LARGE", "Plik przekracza maksymalny dozwolony rozmiar")

    max_edge = photo_max_edge_px if kind == "vehicle_photo" else None
    width_px: int | None = None
    height_px: int | None = None
    if expected_mime == "application/pdf":
        sanitized = _validate_and_sanitize_pdf(raw_bytes, max_bytes=max_bytes)
    elif expected_mime in ("image/png", "image/jpeg", "image/webp"):
        sanitized, width_px, height_px = _validate_and_reencode_image(
            raw_bytes, expected_mime=expected_mime, max_pixels=max_pixels, max_edge=max_edge
        )
    else:
        raise ApiError(422, "INVALID_FILE_FORMAT", "Niedozwolony format pliku")

    digest = hashlib.sha256(sanitized).hexdigest()
    return ValidatedUpload(
        safe_name=safe_name,
        mime_type=expected_mime,
        payload=sanitized,
        sha256=digest,
        width_px=width_px,
        height_px=height_px,
    )


class UnconfiguredAttachmentStore:
    """Fail-closed attachment store used when non-local persistent storage is not configured."""

    def write_quarantine(self, payload: bytes) -> tuple[str, Path]:
        raise ApiError(
            503,
            "UPLOAD_STORAGE_UNCONFIGURED",
            "Skonfiguruj trwały prywatny wolumen plików przed zapisem dokumentów",
        )

    def quarantine_path(self, storage_key: str) -> Path:
        raise FileNotFoundError(storage_key)

    def promote_to_clean(self, storage_key: str) -> Path:
        raise ApiError(
            503,
            "UPLOAD_STORAGE_UNCONFIGURED",
            "Skonfiguruj trwały prywatny wolumen plików przed zapisem dokumentów",
        )

    def read_clean(self, storage_key: str) -> bytes:
        raise FileNotFoundError(storage_key)

    def remove(self, storage_key: str | None) -> None:
        return None


class PrivateAttachmentStore:
    """Private filesystem store with quarantine/clean separation outside webroot."""

    def __init__(self, root: str | Path) -> None:
        base = Path(root)
        if base.is_symlink():
            raise RuntimeError("Upload storage directory must not be a symlink")
        base.mkdir(parents=True, exist_ok=True, mode=0o700)
        self.root = base.resolve()
        repo_root = Path(__file__).resolve().parents[4]
        for forbidden in (repo_root / "frontend", repo_root / "backend" / "app"):
            if self.root == forbidden or forbidden in self.root.parents:
                raise RuntimeError("Upload storage directory must reside outside webroot and code")
        self.quarantine_dir = self.root / "quarantine"
        self.clean_dir = self.root / "clean"
        self.quarantine_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
        self.clean_dir.mkdir(parents=True, exist_ok=True, mode=0o700)

    def _safe_key(self, storage_key: str) -> str:
        if not re.fullmatch(r"[0-9a-f]{32}", storage_key):
            raise ValueError("Invalid storage key")
        return storage_key

    def quarantine_path(self, storage_key: str) -> Path:
        key = self._safe_key(storage_key)
        target = self.quarantine_dir / key
        if not target.is_file() or target.is_symlink():
            raise FileNotFoundError(key)
        return target

    def write_quarantine(self, payload: bytes) -> tuple[str, Path]:
        key = uuid4().hex
        target = self.quarantine_dir / key
        flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0)
        fd = os.open(target, flags, 0o600)
        written = 0
        view = memoryview(payload)
        try:
            while written < len(view):
                chunk = os.write(fd, view[written:])
                if chunk <= 0:
                    raise OSError("Short write returned zero bytes")
                written += chunk
            os.fsync(fd)
        except OSError as exc:
            os.close(fd)
            try:
                target.unlink(missing_ok=True)
            except OSError:
                pass
            raise ApiError(
                503,
                "STORAGE_WRITE_FAILED",
                "Nie udało się zapisać pliku na magazynie — zachowano poprzedni stan",
            ) from exc
        os.close(fd)
        return key, target

    def promote_to_clean(self, storage_key: str) -> Path:
        key = self._safe_key(storage_key)
        src = self.quarantine_dir / key
        dst = self.clean_dir / key
        src.replace(dst)
        return dst

    def read_clean(self, storage_key: str) -> bytes:
        key = self._safe_key(storage_key)
        target = self.clean_dir / key
        if not target.is_file() or target.is_symlink():
            raise FileNotFoundError(key)
        return target.read_bytes()

    def remove(self, storage_key: str | None) -> None:
        if not storage_key:
            return
        key = self._safe_key(storage_key)
        for folder in (self.quarantine_dir, self.clean_dir):
            candidate = folder / key
            try:
                if candidate.exists() or candidate.is_symlink():
                    candidate.unlink()
            except OSError:
                pass


def export_attachments_archive(store: PrivateAttachmentStore, archive_path: Path) -> int:
    """Create a compressed tar archive of all quarantine and clean files alongside DB backup."""
    count = 0
    with tarfile.open(archive_path, "w:gz") as tar:
        for bucket in ("quarantine", "clean"):
            folder = store.root / bucket
            if not folder.is_dir():
                continue
            for item in sorted(folder.iterdir()):
                if (
                    item.is_file()
                    and not item.is_symlink()
                    and re.fullmatch(r"[0-9a-f]{32}", item.name)
                ):
                    tar.add(item, arcname=f"{bucket}/{item.name}")
                    count += 1
    return count


def restore_attachments_archive(store: PrivateAttachmentStore, archive_path: Path) -> int:
    """Safely restore attachment files from an exported archive without path traversal."""
    restored = 0
    with tarfile.open(archive_path, "r:gz") as tar:
        for member in tar.getmembers():
            if not member.isfile():
                continue
            if not re.fullmatch(r"(quarantine|clean)/[0-9a-f]{32}", member.name):
                raise ValueError(f"Unsafe archive entry: {member.name}")
            extracted = tar.extractfile(member)
            if extracted is None:
                continue
            target = store.root / member.name
            target.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
            target.write_bytes(extracted.read())
            restored += 1
    return restored


def reconcile_attachment_store(store: PrivateAttachmentStore, known_keys: set[str]) -> list[str]:
    """Remove orphaned filesystem keys absent from PostgreSQL metadata."""
    removed: list[str] = []
    for folder in (store.quarantine_dir, store.clean_dir):
        if not folder.is_dir():
            continue
        for item in sorted(folder.iterdir()):
            if item.is_file() and re.fullmatch(r"[0-9a-f]{32}", item.name):
                if item.name not in known_keys:
                    item.unlink(missing_ok=True)
                    removed.append(item.name)
    return removed


def rescan_quarantined_attachments(
    session,
    store: PrivateAttachmentStore | UnconfiguredAttachmentStore,
    scanner: MalwareScanner,
    *,
    vehicle_id: UUID | None = None,
) -> int:
    """Re-scan quarantined or scanner_unavailable files once a scanner becomes available."""
    from sqlalchemy import select

    from app.core.models import Vehicle

    if isinstance(scanner, UnconfiguredMalwareScanner) or isinstance(
        store, UnconfiguredAttachmentStore
    ):
        return 0
    stmt = select(VehicleAttachment).where(
        VehicleAttachment.scan_status.in_(("quarantined", "scanner_unavailable")),
        VehicleAttachment.storage_key.is_not(None),
    )
    if vehicle_id is not None:
        stmt = stmt.where(VehicleAttachment.vehicle_id == vehicle_id)
    pending = session.scalars(stmt.with_for_update()).all()
    if not pending:
        return 0
    promoted = 0
    now = datetime.now(UTC)
    for item in pending:
        if not item.storage_key:
            continue
        try:
            qpath = store.quarantine_path(item.storage_key)
        except FileNotFoundError:
            continue
        try:
            verdict = scanner.scan(qpath, mime_type=item.mime_type)
        except Exception:  # noqa: BLE001
            continue
        if verdict.status == "clean":
            store.promote_to_clean(item.storage_key)
            item.scan_status = "clean"
            item.scan_code = None
            item.updated_at = now
            if item.kind == "vehicle_photo":
                veh = session.get(Vehicle, item.vehicle_id)
                if veh is not None:
                    veh.photo_version += 1
            promoted += 1
        elif verdict.status == "rejected":
            store.remove(item.storage_key)
            item.storage_key = None
            item.scan_status = "rejected"
            item.scan_code = verdict.code or "MALWARE_REJECTED"
            item.updated_at = now
    session.commit()
    return promoted


def serialize_document_item(item: VehicleAttachment) -> dict:
    return {
        "id": str(item.id),
        "vehicle_id": str(item.vehicle_id),
        "kind": item.kind,
        "name": item.original_name,
        "mime_type": item.mime_type,
        "size_bytes": item.size_bytes,
        "status": item.scan_status,
        "available": item.scan_status == "clean" and item.storage_key is not None,
        "code": item.scan_code,
        "version": item.version,
        "created_at": item.created_at.astimezone(UTC).isoformat().replace("+00:00", "Z"),
        "updated_at": item.updated_at.astimezone(UTC).isoformat().replace("+00:00", "Z"),
    }


def serialize_photo_state(vehicle_photo_version: int, photo: VehicleAttachment | None) -> dict:
    if photo is None:
        return {
            "available": False,
            "version": vehicle_photo_version,
            "status": "none",
            "code": None,
            "mime_type": None,
            "size_bytes": None,
            "width_px": None,
            "height_px": None,
            "updated_at": None,
        }
    return {
        "available": photo.scan_status == "clean" and photo.storage_key is not None,
        "version": vehicle_photo_version,
        "status": photo.scan_status,
        "code": photo.scan_code,
        "mime_type": photo.mime_type,
        "size_bytes": photo.size_bytes,
        "width_px": photo.width_px,
        "height_px": photo.height_px,
        "updated_at": photo.updated_at.astimezone(UTC).isoformat().replace("+00:00", "Z"),
    }
