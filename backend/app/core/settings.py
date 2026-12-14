"""Application settings; credentials never appear in repr or error messages."""

import json
import tempfile
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlsplit

from app.core.config import ConfigurationError, load_environment

DEFAULT_STALE_SECONDS = 900


def _seconds(values: Mapping[str, str], name: str, default: int, minimum: int, maximum: int) -> int:
    try:
        value = int(values.get(name, str(default)))
    except (TypeError, ValueError):
        raise ConfigurationError(
            f"{name}: wymagany czas od {minimum} do {maximum} sekund"
        ) from None
    if not minimum <= value <= maximum:
        raise ConfigurationError(f"{name}: wymagany czas od {minimum} do {maximum} sekund")
    return value


@dataclass(frozen=True)
class Settings:
    database_url: str = field(repr=False)
    origins: tuple[str, ...] = ("http://127.0.0.1:5173", "http://localhost:5173")
    cookie_secure: bool = False
    session_hours: int = 12
    sync_enabled: bool = False
    sync_interval_seconds: int = 60
    stale_seconds: int = DEFAULT_STALE_SECONDS
    webfleet_account: str = field(default="", repr=False)
    api_docs_enabled: bool = True
    backup_state_dir: str = ""
    tls_cert_path: str = ""
    tls_warning_days: int = 21
    tls_critical_days: int = 7
    disk_path: str = "."
    upload_storage_dir: str = field(
        default_factory=lambda: str(Path(tempfile.gettempdir()) / "fleet-flow-private-uploads")
    )
    upload_storage_configured: bool = True
    upload_max_file_bytes: int = 10 * 1024 * 1024
    upload_max_files_per_kind: int = 3
    upload_photo_max_edge_px: int = 1024
    upload_max_image_pixels: int = 40_000_000
    alert_email_dispatch_enabled: bool = False
    public_app_url: str = ""
    clamav_host: str = ""
    clamav_port: int = 3310
    clamav_timeout_seconds: int = 20
    fuel_pin_keys: tuple[str, ...] = field(default=(), repr=False)

    @property
    def local_api_docs(self) -> bool:
        return (
            self.api_docs_enabled
            and bool(self.origins)
            and all(
                urlsplit(origin).hostname in ("localhost", "127.0.0.1", "::1")
                for origin in self.origins
            )
        )

    @classmethod
    def from_environment(cls, values: Mapping[str, str] | None = None) -> "Settings":
        values = values if values is not None else load_environment()
        database_url = values.get("DATABASE_URL", "")
        if not database_url.startswith("postgresql+psycopg://"):
            raise ConfigurationError("Uzupełnij DATABASE_URL (postgresql+psycopg)")
        raw_origins = values.get("CORS_ORIGINS", "http://127.0.0.1:5173")
        try:
            entries = (
                json.loads(raw_origins) if raw_origins.startswith("[") else raw_origins.split(",")
            )
            origins = tuple(item.strip().rstrip("/") for item in entries if item.strip())
        except (ValueError, AttributeError, TypeError):
            raise ConfigurationError("Niepoprawne CORS_ORIGINS") from None
        secure = values.get("COOKIE_SECURE", "false").lower() == "true"
        for origin in origins:
            parsed = urlsplit(origin)
            if parsed.scheme not in ("http", "https") or not parsed.hostname:
                raise ConfigurationError("Niepoprawne CORS_ORIGINS")
            if parsed.scheme == "http" and parsed.hostname not in ("localhost", "127.0.0.1"):
                raise ConfigurationError("Zdalny dostęp wymaga HTTPS")
            if parsed.scheme == "https" and not secure:
                raise ConfigurationError("HTTPS wymaga COOKIE_SECURE=true")
        if not origins:
            raise ConfigurationError("CORS_ORIGINS nie może być puste")
        local = all(
            urlsplit(origin).hostname in ("localhost", "127.0.0.1", "::1") for origin in origins
        )
        docs = values.get("API_DOCS_ENABLED", "true" if local else "false").lower()
        if docs not in ("true", "false"):
            raise ConfigurationError("API_DOCS_ENABLED: wymagane true albo false")
        if docs == "true" and not local:
            raise ConfigurationError("Dokumentacja API jest dostępna wyłącznie lokalnie")
        default_uploads = str(Path(tempfile.gettempdir()) / "fleet-flow-private-uploads")
        raw_upload_dir = values.get("FLEET_FLOW_UPLOAD_DIR", "").strip()
        if local:
            upload_dir = raw_upload_dir or default_uploads
            upload_configured = True
        else:
            temp_root = Path(tempfile.gettempdir()).resolve()
            tmp_posix = Path("/tmp").resolve()
            candidate_path = Path(raw_upload_dir).resolve() if raw_upload_dir else None
            in_temp = candidate_path is not None and (
                candidate_path == temp_root
                or temp_root in candidate_path.parents
                or candidate_path == tmp_posix
                or tmp_posix in candidate_path.parents
            )
            if not raw_upload_dir or in_temp:
                upload_dir = ""
                upload_configured = False
            else:
                upload_dir = raw_upload_dir
                upload_configured = True
        raw_public_url = values.get("PUBLIC_APP_URL", "").strip().rstrip("/")
        if raw_public_url:
            parsed_pub = urlsplit(raw_public_url)
            if parsed_pub.scheme != "https" or not parsed_pub.hostname:
                raise ConfigurationError("PUBLIC_APP_URL wymaga poprawnego adresu HTTPS")
        alert_dispatch_raw = values.get("ALERT_EMAIL_DISPATCH_ENABLED", "false").lower()
        if alert_dispatch_raw not in ("true", "false"):
            raise ConfigurationError("ALERT_EMAIL_DISPATCH_ENABLED: wymagane true albo false")
        return cls(
            database_url=database_url,
            origins=origins,
            cookie_secure=secure,
            sync_enabled=values.get("SYNC_ENABLED", "false").lower() == "true",
            sync_interval_seconds=_seconds(values, "SYNC_INTERVAL_SECONDS", 60, 10, 86400),
            stale_seconds=_seconds(values, "STALE_SECONDS", DEFAULT_STALE_SECONDS, 1, 604800),
            webfleet_account=values.get("WEBFLEET_ACCOUNT", ""),
            api_docs_enabled=docs == "true",
            backup_state_dir=values.get("FLEET_FLOW_BACKUP_STATE", "").strip(),
            tls_cert_path=values.get("TLS_CERT_PATH", "").strip(),
            tls_warning_days=_seconds(values, "TLS_WARNING_DAYS", 21, 1, 365),
            tls_critical_days=_seconds(values, "TLS_CRITICAL_DAYS", 7, 1, 365),
            fuel_pin_keys=_fuel_pin_keys(values),
            disk_path=values.get("FLEET_FLOW_DISK_PATH", ".").strip() or ".",
            upload_storage_dir=upload_dir,
            clamav_host=values.get("CLAMAV_HOST", "").strip(),
            clamav_port=_seconds(values, "CLAMAV_PORT", 3310, 1, 65535),
            clamav_timeout_seconds=_seconds(values, "CLAMAV_TIMEOUT_SECONDS", 20, 1, 60),
            upload_storage_configured=upload_configured,
            upload_max_file_bytes=_seconds(
                values, "UPLOAD_MAX_FILE_BYTES", 10 * 1024 * 1024, 1024, 50 * 1024 * 1024
            ),
            upload_max_files_per_kind=_seconds(values, "UPLOAD_MAX_FILES_PER_KIND", 3, 1, 20),
            upload_photo_max_edge_px=_seconds(values, "UPLOAD_PHOTO_MAX_EDGE_PX", 1024, 128, 4096),
            upload_max_image_pixels=_seconds(
                values, "UPLOAD_MAX_IMAGE_PIXELS", 40_000_000, 65536, 100_000_000
            ),
            alert_email_dispatch_enabled=alert_dispatch_raw == "true",
            public_app_url=raw_public_url,
        )


def _fuel_pin_keys(values):
    try:
        keys = json.loads(values.get("FUEL_CARD_PIN_KEYS", "").strip() or "[]")
        if (
            not isinstance(keys, list)
            or len(keys) > 4
            or any(not isinstance(key, str) for key in keys)
        ):
            raise ValueError
        if keys:
            from cryptography.fernet import Fernet

            for key in keys:
                Fernet(key)
        return tuple(keys)
    except (ValueError, TypeError):
        raise ConfigurationError(
            "FUEL_CARD_PIN_KEYS: wymagana lista poprawnych kluczy szyfrujących"
        ) from None
