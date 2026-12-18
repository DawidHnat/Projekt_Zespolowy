"""SCRUM-58: synthetic security, quarantine, metadata-stripping, IDOR, and persistence tests."""

import os
import struct
import subprocess
import sys
import zlib
from datetime import UTC, datetime
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from app.core.models import Base, SyncState, Vehicle
from app.core.settings import Settings
from app.main import create_app
from app.modules.auth.models import User
from app.modules.auth.service import password_hasher
from app.modules.fleet.documents import (
    PNG_SIGNATURE,
    SyntheticMalwareScanner,
    UnconfiguredMalwareScanner,
)
from app.modules.fleet.sync import account_key, apply_records

ORIGIN = {"Origin": "http://127.0.0.1:5173"}


def _png_chunk(tag: bytes, payload: bytes) -> bytes:
    crc = zlib.crc32(tag + payload) & 0xFFFFFFFF
    return struct.pack(">I", len(payload)) + tag + payload + struct.pack(">I", crc)


def make_png(
    width: int = 16,
    height: int = 16,
    *,
    rgb: tuple[int, int, int] = (20, 90, 180),
    text_meta: bytes | None = None,
) -> bytes:
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    raw = b"".join(b"\x00" + bytes(rgb) * width for _ in range(height))
    chunks = [_png_chunk(b"IHDR", ihdr)]
    if text_meta is not None:
        chunks.append(_png_chunk(b"tEXt", b"Comment\x00" + text_meta))
        chunks.append(_png_chunk(b"eXIf", b"MM\x00*\x00\x00\x00\x08GPSLatitude-54.352"))
    chunks.append(_png_chunk(b"IDAT", zlib.compress(raw)))
    chunks.append(_png_chunk(b"IEND", b""))
    return PNG_SIGNATURE + b"".join(chunks)


def make_jpeg(
    width: int = 16,
    height: int = 16,
    *,
    exif_payload: bytes | None = b"Exif\x00\x00GPS-SECRET-54.352",
) -> bytes:
    from io import BytesIO

    from PIL import Image

    buf = BytesIO()
    Image.new("RGB", (width, height), (30, 120, 210)).save(buf, format="JPEG", quality=85)
    raw = buf.getvalue()
    if exif_payload:
        app1 = b"\xff\xe1" + struct.pack(">H", len(exif_payload) + 2) + exif_payload
        comment = b"CameraOwner=JanSyntetyczny"
        com = b"\xff\xfe" + struct.pack(">H", len(comment) + 2) + comment
        return raw[:2] + app1 + com + raw[2:]
    return raw


def make_webp(width: int = 16, height: int = 16, *, with_exif: bool = True) -> bytes:
    from io import BytesIO

    from PIL import Image

    buf = BytesIO()
    Image.new("RGB", (width, height), (50, 150, 90)).save(buf, format="WEBP", quality=80)
    raw = bytearray(buf.getvalue())
    if with_exif:
        exif = b"Exif\x00\x00SECRET-WEBP-GPS"
        chunk = bytearray(b"EXIF" + struct.pack("<I", len(exif)) + exif)
        if len(exif) & 1:
            chunk.append(0)
        raw.extend(chunk)
        struct.pack_into("<I", raw, 4, len(raw) - 8)
    return bytes(raw)


def make_pdf(*, active_token: bytes | None = None, compressed_token: bytes | None = None) -> bytes:
    if active_token or compressed_token:
        body = b"1 0 obj\n<< /Type /Catalog "
        if active_token:
            body += active_token + b" "
        body += b">>\nendobj\n"
        if compressed_token:
            comp = zlib.compress(b"<< " + compressed_token + b" >>")
            body += (
                b"2 0 obj\n<< /Filter /FlateDecode /Length "
                + str(len(comp)).encode("ascii")
                + b" >>\nstream\n"
                + comp
                + b"\nendstream\nendobj\n"
            )
        return b"%PDF-1.4\n" + body + b"%%EOF\n"

    from io import BytesIO

    from pypdf import PdfWriter

    writer = PdfWriter()
    writer.add_blank_page(width=200, height=200)
    buf = BytesIO()
    writer.write(buf)
    return buf.getvalue()


def make_pdf_with_marker(marker: bytes) -> bytes:
    from io import BytesIO

    from pypdf import PdfWriter
    from pypdf.generic import DecodedStreamObject, NameObject

    writer = PdfWriter()
    page = writer.add_blank_page(width=200, height=200)
    stream = DecodedStreamObject()
    stream.set_data(b"% " + marker + b"\n")
    page[NameObject("/Contents")] = writer._add_object(stream)
    buf = BytesIO()
    writer.write(buf)
    return buf.getvalue()


def test_dates_quarantine_fail_closed_formats_limits_idor_and_restart_persistence(tmp_path):
    db_file = tmp_path / "docs.sqlite"
    upload_dir = tmp_path / "private_uploads"
    engine = create_engine(
        f"sqlite:///{db_file}",
        connect_args={"check_same_thread": False},
    )
    Base.metadata.create_all(engine)

    settings = Settings(
        database_url=f"sqlite:///{db_file}",
        webfleet_account="account-alpha",
        upload_storage_dir=str(upload_dir),
        upload_max_file_bytes=64 * 1024,
        upload_max_files_per_kind=3,
        upload_photo_max_edge_px=1024,
    )
    app = create_app(settings, engine=engine)
    source_a = account_key("account-alpha")
    source_b = account_key("account-bravo")
    now = datetime.now(UTC)

    with app.state.sessions() as session:
        session.add_all(
            [
                User(
                    username="editor-one",
                    display_name="Edytor Jeden",
                    role="editor",
                    password_hash=password_hasher.hash("synthetic-editor-pass"),
                ),
                User(
                    username="viewer-two",
                    display_name="Podgląd Dwa",
                    role="viewer",
                    password_hash=password_hasher.hash("synthetic-viewer-pass"),
                ),
                SyncState(source_account=source_a, last_success_at=now),
                SyncState(source_account=source_b, last_success_at=now),
            ]
        )
        v1 = Vehicle(source_account=source_a, external_uid="wf-a-1", name="Auto Alpha 1")
        v2 = Vehicle(source_account=source_a, external_uid="wf-a-2", name="Auto Alpha 2")
        foreign = Vehicle(source_account=source_b, external_uid="wf-b-1", name="Auto Obce")
        session.add_all([v1, v2, foreign])
        session.commit()
        v1_id, v2_id, foreign_id = str(v1.id), str(v2.id), str(foreign.id)

    with TestClient(app) as client_editor, TestClient(app) as client_viewer:
        # Unauthenticated requests are rejected.
        assert client_editor.get(f"/api/v1/fleet/vehicles/{v1_id}/documents").status_code == 401

        assert (
            client_editor.post(
                "/api/v1/auth/login",
                headers=ORIGIN,
                json={"username": "editor-one", "password": "synthetic-editor-pass"},
            ).status_code
            == 200
        )
        assert (
            client_viewer.post(
                "/api/v1/auth/login",
                headers=ORIGIN,
                json={"username": "viewer-two", "password": "synthetic-viewer-pass"},
            ).status_code
            == 200
        )

        # 1. Manual dates (past, future, null) survive WEBFLEET sync; viewer cannot modify dates.
        dates_res = client_editor.patch(
            f"/api/v1/fleet/vehicles/{v1_id}/documents/dates",
            headers=ORIGIN,
            json={
                "card_version": 1,
                "inspection_due_on": "2024-01-15",
                "insurance_due_on": "2027-12-31",
            },
        )
        assert dates_res.status_code == 200
        assert dates_res.json()["inspection_due_on"] == "2024-01-15"
        assert dates_res.json()["insurance_due_on"] == "2027-12-31"
        assert (
            client_viewer.patch(
                f"/api/v1/fleet/vehicles/{v1_id}/documents/dates",
                headers=ORIGIN,
                json={"card_version": 2, "inspection_due_on": None},
            ).status_code
            == 403
        )
        with app.state.sessions() as session:
            apply_records(
                session,
                source_a,
                {
                    "wf-a-1": {"objectname": "Auto Alpha 1"},
                    "wf-a-2": {"objectname": "Auto Alpha 2"},
                },
                {},
                now,
            )
            session.commit()
        after_sync = client_viewer.get(f"/api/v1/fleet/vehicles/{v1_id}/documents").json()
        assert after_sync["inspection_due_on"] == "2024-01-15"
        assert after_sync["insurance_due_on"] == "2027-12-31"

        # 2. Default UnconfiguredMalwareScanner is FAIL-CLOSED: file cannot be downloaded.
        assert isinstance(app.state.malware_scanner, UnconfiguredMalwareScanner)
        unscanned = client_editor.post(
            f"/api/v1/fleet/vehicles/{v2_id}/documents?kind=inspection",
            headers={
                **ORIGIN,
                "Content-Type": "application/pdf",
                "X-Upload-Filename": "badanie_unscanned.pdf",
            },
            content=make_pdf(),
        )
        assert unscanned.status_code == 201
        assert unscanned.json()["status"] == "scanner_unavailable"
        assert unscanned.json()["available"] is False
        blocked_dl = client_viewer.get(
            f"/api/v1/fleet/vehicles/{v2_id}/documents/{unscanned.json()['id']}/content"
        )
        assert blocked_dl.status_code == 409
        assert blocked_dl.json()["error"]["code"] == "FILE_NOT_AVAILABLE"

        # Enable deterministic synthetic scanner for upload/replace/reject QA scenarios.
        app.state.malware_scanner = SyntheticMalwareScanner()

        # 3. Format spoofing, path traversal, active PDF content, and stream cap (>64 KB).
        assert (
            client_editor.post(
                f"/api/v1/fleet/vehicles/{v1_id}/documents?kind=inspection",
                headers={
                    **ORIGIN,
                    "Content-Type": "application/pdf",
                    "X-Upload-Filename": "../traversal.pdf",
                },
                content=make_pdf(),
            ).status_code
            == 422
        )
        # PNG bytes disguised as .pdf -> rejected!
        spoof = client_editor.post(
            f"/api/v1/fleet/vehicles/{v1_id}/documents?kind=inspection",
            headers={
                **ORIGIN,
                "Content-Type": "application/pdf",
                "X-Upload-Filename": "spoofed.pdf",
            },
            content=make_png(),
        )
        assert spoof.status_code == 422
        assert spoof.json()["error"]["code"] == "INVALID_FILE_FORMAT"

        # Active PDF content (/JavaScript raw and inside compressed FlateDecode stream) -> rejected!
        for bad_pdf in (
            make_pdf(active_token=b"/JavaScript (app.alert(1))"),
            make_pdf(active_token=b"/#4aavaScript (1)"),
            make_pdf(compressed_token=b"/OpenAction << /S /Launch >>"),
        ):
            res_pdf = client_editor.post(
                f"/api/v1/fleet/vehicles/{v1_id}/documents?kind=inspection",
                headers={
                    **ORIGIN,
                    "Content-Type": "application/pdf",
                    "X-Upload-Filename": "active.pdf",
                },
                content=bad_pdf,
            )
            assert res_pdf.status_code == 422
            assert res_pdf.json()["error"]["code"] == "UNSAFE_FILE_CONTENT"

        # Oversized stream (> 64 KB configured cap) -> 413 FILE_TOO_LARGE.
        too_big = client_editor.post(
            f"/api/v1/fleet/vehicles/{v1_id}/documents?kind=inspection",
            headers={
                **ORIGIN,
                "Content-Type": "application/pdf",
                "X-Upload-Filename": "huge.pdf",
            },
            content=b"%PDF-1.4\n" + (b"A" * 70_000) + b"\n%%EOF\n",
        )
        assert too_big.status_code == 413
        assert too_big.json()["error"]["code"] == "FILE_TOO_LARGE"

        # PDF rejected on vehicle_photo endpoint.
        assert (
            client_editor.put(
                f"/api/v1/fleet/vehicles/{v1_id}/photo",
                headers={
                    **ORIGIN,
                    "Content-Type": "application/pdf",
                    "X-Upload-Filename": "skan.pdf",
                },
                content=make_pdf(),
            ).status_code
            == 422
        )

        # 4. Upload up to 3 inspection scans (multipart + raw, stripped EXIF) + 4th blocked.
        doc_ids = []
        first_doc = client_editor.post(
            f"/api/v1/fleet/vehicles/{v1_id}/documents",
            headers=ORIGIN,
            data={"kind": "inspection"},
            files={"file": ("badanie_1.jpg", make_jpeg(), "image/jpeg")},
        )
        assert first_doc.status_code == 201
        doc_ids.append(first_doc.json()["id"])

        dl_jpg = client_viewer.get(f"/api/v1/fleet/vehicles/{v1_id}/documents/{doc_ids[0]}/content")
        assert dl_jpg.status_code == 200
        assert b"GPS-SECRET" not in dl_jpg.content
        assert b"CameraOwner" not in dl_jpg.content
        assert "sandbox" in dl_jpg.headers["content-security-policy"]

        for idx in (2, 3):
            extra = client_editor.post(
                f"/api/v1/fleet/vehicles/{v1_id}/documents?kind=inspection",
                headers={
                    **ORIGIN,
                    "Content-Type": "application/pdf",
                    "X-Upload-Filename": f"badanie_{idx}.pdf",
                },
                content=make_pdf(),
            )
            assert extra.status_code == 201
            doc_ids.append(extra.json()["id"])

        fourth = client_editor.post(
            f"/api/v1/fleet/vehicles/{v1_id}/documents?kind=inspection",
            headers={
                **ORIGIN,
                "Content-Type": "application/pdf",
                "X-Upload-Filename": "badanie_4.pdf",
            },
            content=make_pdf(),
        )
        assert fourth.status_code == 409
        assert fourth.json()["error"]["code"] == "DOCUMENT_LIMIT_REACHED"

        # Insurance quota is independent of inspection quota!
        ins_doc = client_editor.post(
            f"/api/v1/fleet/vehicles/{v1_id}/documents?kind=insurance",
            headers={
                **ORIGIN,
                "Content-Type": "application/pdf",
                "X-Upload-Filename": "polisa_oc.pdf",
            },
            content=make_pdf(),
        )
        assert ins_doc.status_code == 201

        # 5. Shared vehicle photo: >1024px PNG downscaled to <=1024px & EXIF stripped;
        # viewer sees identical photo in separate session and cannot modify/delete!
        large_png = make_png(1280, 640, text_meta=b"PrivateAuthorMeta")
        photo_up = client_editor.put(
            f"/api/v1/fleet/vehicles/{v1_id}/photo",
            headers={
                **ORIGIN,
                "Content-Type": "image/png",
                "X-Upload-Filename": "auto_duze.png",
            },
            content=large_png,
        )
        assert photo_up.status_code == 200
        assert photo_up.json()["available"] is True
        assert photo_up.json()["version"] == 1
        assert photo_up.json()["width_px"] == 1024
        assert photo_up.json()["height_px"] == 512

        viewer_photo = client_viewer.get(f"/api/v1/fleet/vehicles/{v1_id}/photo/content")
        assert viewer_photo.status_code == 200
        assert b"PrivateAuthorMeta" not in viewer_photo.content
        assert b"GPSLatitude" not in viewer_photo.content
        assert (
            client_viewer.put(
                f"/api/v1/fleet/vehicles/{v1_id}/photo",
                headers={
                    **ORIGIN,
                    "Content-Type": "image/webp",
                    "X-Upload-Filename": "viewer.webp",
                },
                content=make_webp(),
            ).status_code
            == 403
        )
        assert (
            client_viewer.delete(
                f"/api/v1/fleet/vehicles/{v1_id}/photo", headers=ORIGIN
            ).status_code
            == 403
        )

        # 6. Atomic replacement: failed validation or scan error preserves old photo & doc.
        bad_malware_png = make_png(
            16, 16, rgb=(1, 2, 3)
        )  # Note: metadata stripped before scan; embed marker in PDF for doc & scanner error!
        malware_pdf = make_pdf_with_marker(SyntheticMalwareScanner.MALWARE_MARKER)
        scanner_err_pdf = make_pdf_with_marker(SyntheticMalwareScanner.ERROR_MARKER)
        assert (
            client_editor.put(
                f"/api/v1/fleet/vehicles/{v1_id}/documents/{doc_ids[1]}",
                headers={
                    **ORIGIN,
                    "Content-Type": "application/pdf",
                    "X-Upload-Filename": "infected.pdf",
                },
                content=malware_pdf,
            ).status_code
            == 422
        )
        assert (
            client_editor.put(
                f"/api/v1/fleet/vehicles/{v1_id}/documents/{doc_ids[1]}",
                headers={
                    **ORIGIN,
                    "Content-Type": "application/pdf",
                    "X-Upload-Filename": "scan_fail.pdf",
                },
                content=scanner_err_pdf,
            ).status_code
            == 503
        )
        # Previous clean document is still downloadable and version is still 1!
        preserved_doc = client_viewer.get(
            f"/api/v1/fleet/vehicles/{v1_id}/documents/{doc_ids[1]}/content"
        )
        assert preserved_doc.status_code == 200
        assert preserved_doc.headers["etag"] == '"doc-v1"'

        # Switch scanner to Unconfigured during photo replace -> 503 & old photo preserved.
        app.state.malware_scanner = UnconfiguredMalwareScanner()
        assert (
            client_editor.put(
                f"/api/v1/fleet/vehicles/{v1_id}/photo",
                headers={
                    **ORIGIN,
                    "Content-Type": "image/webp",
                    "X-Upload-Filename": "nowe.webp",
                },
                content=make_webp(),
            ).status_code
            == 503
        )
        still_clean_photo = client_viewer.get(f"/api/v1/fleet/vehicles/{v1_id}/photo/content")
        assert still_clean_photo.status_code == 200
        assert still_clean_photo.content == viewer_photo.content
        app.state.malware_scanner = SyntheticMalwareScanner()

        # Clean replacement with WebP strips EXIF and bumps photo_version to 2!
        webp_up = client_editor.put(
            f"/api/v1/fleet/vehicles/{v1_id}/photo",
            headers={
                **ORIGIN,
                "Content-Type": "image/webp",
                "X-Upload-Filename": "nowe.webp",
            },
            content=make_webp(with_exif=True),
        )
        assert webp_up.status_code == 200
        assert webp_up.json()["version"] == 2
        webp_dl = client_viewer.get(f"/api/v1/fleet/vehicles/{v1_id}/photo/content")
        assert webp_dl.status_code == 200
        assert b"SECRET-WEBP-GPS" not in webp_dl.content
        assert bad_malware_png is not None

        # 7. Foreign vehicle ID / cross-vehicle document ID (IDOR) returns 404!
        assert (
            client_editor.get(f"/api/v1/fleet/vehicles/{foreign_id}/documents").status_code == 404
        )
        assert (
            client_editor.get(f"/api/v1/fleet/vehicles/{foreign_id}/photo/content").status_code
            == 404
        )
        assert (
            client_editor.get(
                f"/api/v1/fleet/vehicles/{v2_id}/documents/{doc_ids[0]}/content"
            ).status_code
            == 404
        )
        assert (
            client_editor.delete(
                f"/api/v1/fleet/vehicles/{foreign_id}/photo", headers=ORIGIN
            ).status_code
            == 404
        )

    engine.dispose()

    # 8. Simulate restart: brand-new engine & FastAPI app over same SQLite file & upload_dir!
    restarted_engine = create_engine(
        f"sqlite:///{db_file}", connect_args={"check_same_thread": False}
    )
    restarted_app = create_app(settings, engine=restarted_engine)
    restarted_app.state.malware_scanner = SyntheticMalwareScanner()
    with TestClient(restarted_app) as after_restart:
        assert (
            after_restart.post(
                "/api/v1/auth/login",
                headers=ORIGIN,
                json={"username": "viewer-two", "password": "synthetic-viewer-pass"},
            ).status_code
            == 200
        )
        state = after_restart.get(f"/api/v1/fleet/vehicles/{v1_id}/documents").json()
        assert state["inspection_due_on"] == "2024-01-15"
        assert state["photo"]["available"] is True
        assert state["photo"]["version"] == 2
        assert len(state["items"]) == 4
        assert after_restart.get(f"/api/v1/fleet/vehicles/{v1_id}/photo/content").status_code == 200
        assert (
            after_restart.get(
                f"/api/v1/fleet/vehicles/{v1_id}/documents/{doc_ids[0]}/content"
            ).status_code
            == 200
        )
    restarted_engine.dispose()


def test_postgres_migration_0014_downgrade_guard():
    url = os.environ.get("TEST_DATABASE_URL")
    if not url:
        pytest.skip("Requires an isolated PostgreSQL database")
    parsed = make_url(url)
    assert parsed.host in ("127.0.0.1", "localhost")
    assert parsed.database.startswith("fleet_flow_test")

    def migrate(*args):
        return subprocess.run(
            [sys.executable, "-m", "alembic", *args],
            env={**os.environ, "DATABASE_URL": url, "SYNC_ENABLED": "false"},
            capture_output=True,
            text=True,
        )

    assert migrate("upgrade", "head").returncode == 0
    engine = create_engine(url)
    source = account_key(f"docs-pg-{uuid4().hex}")
    try:
        with Session(engine) as session:
            car = Vehicle(
                source_account=source,
                external_uid="wf-doc-pg",
                name="Auto Dokumenty PG",
                photo_version=1,
            )
            session.add(car)
            session.commit()
            car_id = car.id

        blocked = migrate("downgrade", "0013_manual_vehicles")
        assert blocked.returncode != 0
        assert "SCRUM-58" in (blocked.stderr + blocked.stdout)

        with Session(engine) as session:
            saved = session.get(Vehicle, car_id)
            assert saved is not None and saved.photo_version == 1
    finally:
        with Session(engine) as session:
            for v in session.scalars(select(Vehicle).where(Vehicle.source_account == source)):
                session.delete(v)
            session.commit()
        engine.dispose()


def test_corrupt_media_short_os_write_nonblocking_scan_rescan_archive_and_link_limit(
    tmp_path, monkeypatch
):
    import asyncio
    from threading import Event

    import httpx
    from sqlalchemy.pool import StaticPool

    from app.modules.fleet.documents import (
        PrivateAttachmentStore,
        ScanVerdict,
        VehicleAttachment,
        export_attachments_archive,
        reconcile_attachment_store,
        restore_attachments_archive,
    )

    # 1. Non-local env without persistent upload dir starts cleanly and fails closed on write.
    nonlocal_settings = Settings.from_environment(
        {
            "DATABASE_URL": "postgresql+psycopg://u:p@127.0.0.1/db",
            "CORS_ORIGINS": "https://fleet-flow.pl",
            "COOKIE_SECURE": "true",
            "API_DOCS_ENABLED": "false",
        }
    )
    assert nonlocal_settings.upload_storage_configured is False

    mem_engine = create_engine(
        "sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False}
    )
    Base.metadata.create_all(mem_engine)
    unconfigured_app = create_app(nonlocal_settings, engine=mem_engine)
    source = account_key(nonlocal_settings.webfleet_account)
    with unconfigured_app.state.sessions() as session:
        session.add(
            User(
                username="unconf-ed",
                display_name="Ed",
                role="editor",
                password_hash=password_hasher.hash("synthetic-unconf-pass"),
            )
        )
        session.add(SyncState(source_account=source, last_success_at=datetime.now(UTC)))
        v_unconf = Vehicle(source_account=source, external_uid="wf-u1", name="Unconf")
        session.add(v_unconf)
        session.commit()
        v_unconf_id = str(v_unconf.id)

    https_origin = {"Origin": "https://fleet-flow.pl"}
    with TestClient(unconfigured_app, base_url="https://fleet-flow.pl") as cli_u:
        assert (
            cli_u.post(
                "/api/v1/auth/login",
                headers=https_origin,
                json={"username": "unconf-ed", "password": "synthetic-unconf-pass"},
            ).status_code
            == 200
        )
        up_unconf = cli_u.post(
            f"/api/v1/fleet/vehicles/{v_unconf_id}/documents?kind=inspection",
            headers={
                **https_origin,
                "Content-Type": "application/pdf",
                "X-Upload-Filename": "a.pdf",
            },
            content=make_pdf(),
        )
        assert up_unconf.status_code == 503
        assert up_unconf.json()["error"]["code"] == "UPLOAD_STORAGE_UNCONFIGURED"
    mem_engine.dispose()

    # 2. Full upload, short os.write, corrupt files, rescan, archive restore, link-source limit.
    db_file = tmp_path / "hardened.sqlite"
    upload_dir = tmp_path / "uploads_a"
    engine = create_engine(f"sqlite:///{db_file}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    settings = Settings(
        database_url=f"sqlite:///{db_file}",
        webfleet_account="acc-hardened",
        upload_storage_dir=str(upload_dir),
        upload_max_file_bytes=256 * 1024,
        upload_max_files_per_kind=3,
        upload_max_image_pixels=1024,
    )
    app = create_app(settings, engine=engine)
    src = account_key("acc-hardened")
    with app.state.sessions() as session:
        session.add(
            User(
                username="hard-ed",
                display_name="Edytor",
                role="editor",
                password_hash=password_hasher.hash("synthetic-hard-pass"),
            )
        )
        session.add(SyncState(source_account=src, last_success_at=datetime.now(UTC)))
        v_man = Vehicle(
            source_account=src,
            external_uid=None,
            is_manual=True,
            name="Ręczny",
            license_plate="GD 58001",
            manual_plate_key="GD58001",
        )
        v_src = Vehicle(
            source_account=src,
            external_uid="wf-58-src",
            is_manual=False,
            name="Źródło",
            license_plate="GD 58001",
        )
        session.add_all([v_man, v_src])
        session.commit()
        v_man_id, v_src_id = str(v_man.id), str(v_src.id)

    with TestClient(app) as client:
        assert (
            client.post(
                "/api/v1/auth/login",
                headers=ORIGIN,
                json={"username": "hard-ed", "password": "synthetic-hard-pass"},
            ).status_code
            == 200
        )

        # Initial upload with UnconfiguredMalwareScanner stays in quarantine/, then auto-rescans.
        q_doc = client.post(
            f"/api/v1/fleet/vehicles/{v_man_id}/documents?kind=inspection",
            headers={**ORIGIN, "Content-Type": "application/pdf", "X-Upload-Filename": "q.pdf"},
            content=make_pdf(),
        )
        assert q_doc.status_code == 201 and q_doc.json()["status"] == "scanner_unavailable"
        q_id = q_doc.json()["id"]

        app.state.malware_scanner = SyntheticMalwareScanner()
        rescanned = client.get(f"/api/v1/fleet/vehicles/{v_man_id}/documents")
        assert rescanned.status_code == 200
        assert rescanned.json()["items"][0]["status"] == "clean"
        assert rescanned.json()["items"][0]["available"] is True

        # Corrupt PNG, JPEG, WebP, decompression bomb (>1024 px), and corrupt PDF return 422.
        for fname, mime, payload in (
            ("bad.png", "image/png", PNG_SIGNATURE + b"corrupt"),
            ("bad.jpg", "image/jpeg", b"\xff\xd8\xff\xe0corrupt"),
            ("bad.webp", "image/webp", b"RIFF\x10\x00\x00\x00WEBPcorrupt"),
            ("bomb.png", "image/png", make_png(64, 64)),
            ("bad.pdf", "application/pdf", b"%PDF-1.4\nnot-a-pdf\n%%EOF\n"),
        ):
            bad_res = client.post(
                f"/api/v1/fleet/vehicles/{v_man_id}/documents?kind=insurance",
                headers={**ORIGIN, "Content-Type": mime, "X-Upload-Filename": fname},
                content=payload,
            )
            assert bad_res.status_code == 422

        # Short os.write: 2-part write succeeds; failing write preserves existing clean document.
        real_write = os.write
        calls = {"n": 0}

        def two_part_write(fd, data):
            calls["n"] += 1
            if calls["n"] == 1 and len(data) > 10:
                return real_write(fd, bytes(data[:10]))
            return real_write(fd, bytes(data))

        monkeypatch.setattr(os, "write", two_part_write)
        part_ok = client.post(
            f"/api/v1/fleet/vehicles/{v_man_id}/documents?kind=inspection",
            headers={**ORIGIN, "Content-Type": "application/pdf", "X-Upload-Filename": "part.pdf"},
            content=make_pdf(),
        )
        assert part_ok.status_code == 201

        def failing_write(fd, data):
            raise OSError("disk full")

        monkeypatch.setattr(os, "write", failing_write)
        rep_fail = client.put(
            f"/api/v1/fleet/vehicles/{v_man_id}/documents/{q_id}",
            headers={**ORIGIN, "Content-Type": "application/pdf", "X-Upload-Filename": "fail.pdf"},
            content=make_pdf(),
        )
        assert rep_fail.status_code == 503
        assert rep_fail.json()["error"]["code"] == "STORAGE_WRITE_FAILED"
        monkeypatch.setattr(os, "write", real_write)
        assert (
            client.get(f"/api/v1/fleet/vehicles/{v_man_id}/documents/{q_id}/content").status_code
            == 200
        )

        # Slow scanner does not block concurrent /api/health/ready on the event loop.
        scan_started = Event()
        release_scan = Event()
        scan_finished = Event()

        class SlowScanner:
            def scan(self, path, *, mime_type):
                scan_started.set()
                # Bound the wait so a blocking implementation fails instead of hanging.
                release_scan.wait(timeout=10)
                scan_finished.set()
                return ScanVerdict(status="clean", code=None)

        app.state.malware_scanner = SlowScanner()

        async def _concurrent_probe():
            transport = httpx.ASGITransport(app=app)
            async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as ac:
                login_res = await ac.post(
                    "/api/v1/auth/login",
                    headers=ORIGIN,
                    json={"username": "hard-ed", "password": "synthetic-hard-pass"},
                )
                assert login_res.status_code == 200

                async def do_upload():
                    return await ac.post(
                        f"/api/v1/fleet/vehicles/{v_man_id}/documents?kind=inspection",
                        headers={
                            **ORIGIN,
                            "Content-Type": "application/pdf",
                            "X-Upload-Filename": "slow.pdf",
                        },
                        content=make_pdf(),
                    )

                upload = asyncio.create_task(do_upload())
                try:
                    assert await asyncio.to_thread(scan_started.wait, 10)
                    res = await asyncio.wait_for(ac.get("/api/health/ready"), timeout=10)
                    assert res.status_code == 200
                    # Readiness must complete while the scanner is still waiting.
                    assert not scan_finished.is_set()
                    assert not upload.done()
                finally:
                    release_scan.set()
                    up_res = await upload
                assert up_res.status_code == 201

        asyncio.run(_concurrent_probe())
        app.state.malware_scanner = SyntheticMalwareScanner()

        # link-source rejects exceeding combined document limit (3 + 3 > 3).
        for idx in range(3):
            res_s = client.post(
                f"/api/v1/fleet/vehicles/{v_src_id}/documents?kind=inspection",
                headers={
                    **ORIGIN,
                    "Content-Type": "application/pdf",
                    "X-Upload-Filename": f"src_{idx}.pdf",
                },
                content=make_pdf(),
            )
            assert res_s.status_code == 201
        link_over = client.post(
            f"/api/v1/fleet/vehicles/{v_man_id}/link-source",
            headers=ORIGIN,
            json={"card_version": 1, "source_vehicle_id": v_src_id},
        )
        assert link_over.status_code == 409
        assert link_over.json()["error"]["code"] == "DOCUMENT_LIMIT_EXCEEDED"

    # 3. Export + restore archive into a new upload directory and reconcile orphans.
    archive_tgz = tmp_path / "attachments.tgz"
    exported = export_attachments_archive(app.state.attachment_store, archive_tgz)
    assert exported >= 6
    new_store = PrivateAttachmentStore(tmp_path / "uploads_restored")
    restored = restore_attachments_archive(new_store, archive_tgz)
    assert restored == exported
    (new_store.clean_dir / ("a" * 32)).write_bytes(b"orphan")
    with Session(engine) as session:
        known = {
            k for k in session.scalars(select(VehicleAttachment.storage_key)).all() if k is not None
        }
    removed = reconcile_attachment_store(new_store, known)
    assert removed == ["a" * 32]
    engine.dispose()


def test_documents_and_photo_readable_after_archive_sync_deactivate_and_restore(tmp_path):
    from sqlalchemy.pool import StaticPool

    engine = create_engine(
        "sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False}
    )
    Base.metadata.create_all(engine)
    settings = Settings(
        database_url="sqlite:///:memory:",
        webfleet_account="acc-restore-docs",
        upload_storage_dir=str(tmp_path / "uploads"),
    )
    app = create_app(settings, engine=engine)
    app.state.malware_scanner = SyntheticMalwareScanner()
    source = account_key("acc-restore-docs")
    foreign_source = account_key("acc-other-org")

    with Session(engine) as session:
        session.add_all(
            [
                User(
                    username="docs-editor",
                    display_name="Edytor",
                    role="editor",
                    password_hash=password_hasher.hash("synthetic-editor-pw"),
                ),
                User(
                    username="docs-viewer",
                    display_name="Podgląd",
                    role="viewer",
                    password_hash=password_hasher.hash("synthetic-viewer-pw"),
                ),
            ]
        )
        vehicle = Vehicle(
            source_account=source,
            external_uid="wf-restore-doc-1",
            name="Auto Archiwum Restore",
            license_plate="GD 88581",
            active=True,
            archived=False,
            card_version=1,
            photo_version=1,
        )
        foreign = Vehicle(
            source_account=foreign_source,
            external_uid="wf-foreign-doc-1",
            name="Obcy Pojazd",
            license_plate="WA 99999",
            active=False,
            archived=False,
            card_version=1,
            photo_version=1,
        )
        session.add_all([vehicle, foreign])
        session.commit()
        v_id, foreign_id = str(vehicle.id), str(foreign.id)

    with TestClient(app) as client:
        assert (
            client.post(
                "/api/v1/auth/login",
                headers=ORIGIN,
                json={"username": "docs-editor", "password": "synthetic-editor-pw"},
            ).status_code
            == 200
        )

        doc_res = client.post(
            f"/api/v1/fleet/vehicles/{v_id}/documents?kind=inspection",
            headers={**ORIGIN, "Content-Type": "application/pdf", "X-Upload-Filename": "bt.pdf"},
            content=make_pdf(),
        )
        assert doc_res.status_code == 201
        doc_id = doc_res.json()["id"]

        photo_res = client.put(
            f"/api/v1/fleet/vehicles/{v_id}/photo?photo_version=1",
            headers={**ORIGIN, "Content-Type": "image/png", "X-Upload-Filename": "car.png"},
            content=make_png(24, 24),
        )
        assert photo_res.status_code == 200

        # 1. Archive vehicle -> mutations blocked (409), reads allowed (200)
        arch = client.post(
            f"/api/v1/fleet/vehicles/{v_id}/archive",
            headers=ORIGIN,
            json={"card_version": 1, "reason": "Sprzedany"},
        )
        assert arch.status_code == 200
        assert (
            client.patch(
                f"/api/v1/fleet/vehicles/{v_id}/documents/dates",
                headers=ORIGIN,
                json={"card_version": 2, "inspection_due_on": "2027-01-15"},
            ).status_code
            == 409
        )
        assert client.get(f"/api/v1/fleet/vehicles/{v_id}/documents").status_code == 200

        # 2. Simulate sync deactivating archived vehicle (active=False, archived=True)
        with Session(engine) as session:
            stored = session.get(Vehicle, vehicle.id)
            assert stored is not None
            stored.active = False
            session.commit()

        # 3. Restore vehicle -> active=False, archived=False
        restored = client.post(
            f"/api/v1/fleet/vehicles/{v_id}/restore",
            headers=ORIGIN,
            json={"card_version": 2},
        )
        assert restored.status_code == 200
        assert restored.json()["source_active"] is False
        assert restored.json()["archived"] is False

        # 4. Documents list, binary download, and photo remain readable after restore
        listed = client.get(f"/api/v1/fleet/vehicles/{v_id}/documents")
        assert listed.status_code == 200
        assert [item["id"] for item in listed.json()["items"]] == [doc_id]
        assert listed.json()["photo"]["available"] is True

        content_res = client.get(f"/api/v1/fleet/vehicles/{v_id}/documents/{doc_id}/content")
        assert content_res.status_code == 200
        assert content_res.content.startswith(b"%PDF-")

        photo_get = client.get(f"/api/v1/fleet/vehicles/{v_id}/photo/content")
        assert photo_get.status_code == 200
        assert len(photo_get.content) > 0

        # Editor can update dates after restore; foreign source_account stays 404 (IDOR)
        dates_ok = client.patch(
            f"/api/v1/fleet/vehicles/{v_id}/documents/dates",
            headers=ORIGIN,
            json={"card_version": 3, "inspection_due_on": "2027-02-20"},
        )
        assert dates_ok.status_code == 200
        assert client.get(f"/api/v1/fleet/vehicles/{foreign_id}/documents").status_code == 404
        assert client.get(f"/api/v1/fleet/vehicles/{foreign_id}/photo/content").status_code == 404

        # Viewer can read restored documents/photo but cannot mutate (403)
        assert (
            client.post(
                "/api/v1/auth/login",
                headers=ORIGIN,
                json={"username": "docs-viewer", "password": "synthetic-viewer-pw"},
            ).status_code
            == 200
        )
        assert client.get(f"/api/v1/fleet/vehicles/{v_id}/documents").status_code == 200
        assert (
            client.get(f"/api/v1/fleet/vehicles/{v_id}/documents/{doc_id}/content").status_code
            == 200
        )
        assert client.get(f"/api/v1/fleet/vehicles/{v_id}/photo/content").status_code == 200
        assert (
            client.patch(
                f"/api/v1/fleet/vehicles/{v_id}/documents/dates",
                headers=ORIGIN,
                json={"card_version": 4, "inspection_due_on": "2027-03-01"},
            ).status_code
            == 403
        )

    engine.dispose()


def test_large_binary_scan_pdf_does_not_false_positive_on_stream_bytes():
    import io

    from pypdf import PdfWriter
    from pypdf.generic import ArrayObject, DecodedStreamObject, DictionaryObject, NameObject

    from app.modules.fleet.documents import _validate_and_sanitize_pdf

    # Build a valid PDF with a large (~3 MB) embedded image stream whose binary bytes
    # deliberately contain /aa, /js, /JavaScript and /OpenAction sequences that occur
    # naturally in multi-megabyte JPEG/Flate scans.
    writer = PdfWriter()
    page = writer.add_blank_page(width=595, height=842)
    raw_scan_bytes = b"\xff\xd8\xff\xe0/aa/AA/js/JS/JavaScript/OpenAction" + (
        b"\x13\x7a/aa/js\x9c" * 350_000
    )
    img_stream = DecodedStreamObject()
    img_stream.set_data(raw_scan_bytes)
    img_stream[NameObject("/Type")] = NameObject("/XObject")
    img_stream[NameObject("/Subtype")] = NameObject("/Image")
    img_stream[NameObject("/Width")] = NameObject("/1")
    img_stream[NameObject("/Height")] = NameObject("/1")
    img_stream[NameObject("/ColorSpace")] = NameObject("/DeviceRGB")
    img_stream[NameObject("/BitsPerComponent")] = NameObject("/8")
    img_stream[NameObject("/Filter")] = NameObject("/DCTDecode")
    img_ref = writer._add_object(img_stream)

    flate_pixels = zlib.compress(b"/aa/js/JavaScript/OpenAction" + (b"\x01\x02\x03/aa" * 20_000))
    flate_img = DecodedStreamObject()
    flate_img._data = flate_pixels
    flate_img[NameObject("/Type")] = NameObject("/XObject")
    flate_img[NameObject("/Subtype")] = NameObject("/Image")
    flate_img[NameObject("/Filter")] = NameObject("/FlateDecode")
    flate_ref = writer._add_object(flate_img)

    page[NameObject("/Resources")] = DictionaryObject(
        {
            NameObject("/XObject"): DictionaryObject(
                {NameObject("/Im1"): img_ref, NameObject("/Im2"): flate_ref}
            )
        }
    )
    page[NameObject("/Contents")] = ArrayObject()

    buf = io.BytesIO()
    writer.write(buf)
    pdf_bytes = buf.getvalue()
    assert len(pdf_bytes) > 3_000_000

    sanitized = _validate_and_sanitize_pdf(pdf_bytes, max_bytes=10 * 1024 * 1024)
    assert sanitized.startswith(b"%PDF-")
