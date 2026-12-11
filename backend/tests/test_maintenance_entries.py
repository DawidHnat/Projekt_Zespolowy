"""SCRUM-92: maintenance history with costs, one entry per oil change, archive and files."""

import os
import subprocess
import sys
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, func, select
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from app.core.models import Base, Vehicle
from app.core.settings import Settings
from app.main import create_app
from app.modules.audit.models import AuditEvent
from app.modules.auth.models import User
from app.modules.auth.service import password_hasher
from app.modules.fleet.sync import account_key
from app.modules.maintenance.models import MaintenanceEntry
from app.modules.maintenance.service import WARSAW

ORIGIN = {"Origin": "http://127.0.0.1:5173"}
BASE = "/api/v1/maintenance/entries"


def today() -> date:
    return datetime.now(UTC).astimezone(WARSAW).date()


def seed(app, *, source=None, name="Auto serwisowe"):
    with app.state.sessions() as session:
        vehicle = Vehicle(
            source_account=source or account_key(app.state.settings.webfleet_account),
            external_uid=str(uuid4()),
            name=name,
            license_plate="SYN SRV",
        )
        session.add(vehicle)
        session.commit()
        return str(vehicle.id)


def create(client, vehicle, **fields):
    body = {
        "vehicle_id": vehicle,
        "category": "repair",
        "performed_day": "2026-11-10",
        "description": "Wymiana klocków",
        **fields,
    }
    return client.post(BASE, headers=ORIGIN, json=body)


def listing(client, vehicle, **params):
    response = client.get(BASE, params={"vehicle_id": vehicle, **params})
    assert response.status_code == 200, response.text
    return response.json()


def test_entries_validate_sum_per_currency_and_filter(logged_in):
    app, client = logged_in
    vehicle = seed(app)
    first = create(client, vehicle, amount="450.50", currency="pln", workshop="  Serwis  A ")
    assert first.status_code == 201, first.text
    body = first.json()
    assert body["currency"] == "PLN" and body["amount"] == "450.50"
    assert body["workshop"] == "Serwis A" and body["attachments"] == []
    create(
        client, vehicle, category="tyres", performed_day="2026-11-20", amount="900", currency="PLN"
    )
    create(
        client, vehicle, category="other", performed_day="2026-12-01", amount="120", currency="EUR"
    )
    create(client, vehicle, category="other", performed_day="2026-12-02")  # no cost yet

    data = listing(client, vehicle)
    assert data["total"] == 4
    # Different currencies are never added together or converted.
    assert data["totals"] == [
        {"currency": "EUR", "amount": "120.00", "entries": 1},
        {"currency": "PLN", "amount": "1350.50", "entries": 2},
    ]
    assert data["without_cost"] == 1
    assert {"month": "2026-11", "currency": "PLN", "amount": "1350.50"} in data["months"]
    november = listing(client, vehicle, from_day="2026-11-01", through="2026-11-30")
    assert november["total"] == 2 and november["totals"][0]["currency"] == "PLN"
    tyres = listing(client, vehicle, category="tyres")
    assert [item["category"] for item in tyres["items"]] == ["tyres"]
    assert (
        listing(client, vehicle, page_size=1, page=2)["items"][0]["performed_day"] == "2026-12-01"
    )

    invalid = [
        {"amount": "10"},  # amount without currency
        {"currency": "PLN"},  # currency without amount
        {"currency": "ZŁ", "amount": "1"},
        {"amount": "-1", "currency": "PLN"},
        {"amount": "1.234", "currency": "PLN"},
        {"amount": True, "currency": "PLN"},
        {"description": "   "},
        {"category": "oil"},  # oil entries come only from the oil change
        {"odometer_km": "-5"},
        {"performed_day": "1899-12-31"},
    ]
    for fields in invalid:
        assert create(client, vehicle, **fields).status_code == 422, fields
    future = (today() + timedelta(days=1)).isoformat()
    assert create(client, vehicle, performed_day=future).status_code == 422
    assert (
        client.get(
            BASE, params={"vehicle_id": vehicle, "from_day": "2026-12-01", "through": "2026-11-01"}
        ).status_code
        == 422
    )


def test_corrections_and_archive_keep_history_and_versions(logged_in):
    app, client = logged_in
    vehicle = seed(app)
    entry = create(client, vehicle, amount="100", currency="PLN").json()
    edited = client.patch(
        f"{BASE}/{entry['id']}",
        headers=ORIGIN,
        json={"version": entry["version"], "amount": "120", "workshop": "Serwis B"},
    )
    assert edited.status_code == 200, edited.text
    assert edited.json()["amount"] == "120.00" and edited.json()["version"] == 2
    stale = client.patch(
        f"{BASE}/{entry['id']}", headers=ORIGIN, json={"version": 1, "description": "Stary"}
    )
    assert stale.status_code == 409 and stale.json()["error"]["code"] == "VERSION_CONFLICT"
    cleared = client.patch(
        f"{BASE}/{entry['id']}", headers=ORIGIN, json={"version": 2, "amount": None}
    )
    assert cleared.status_code == 422 and cleared.json()["error"]["code"] == "CURRENCY_REQUIRED"
    unchanged = client.patch(
        f"{BASE}/{entry['id']}", headers=ORIGIN, json={"version": 2, "workshop": "Serwis B"}
    )
    assert unchanged.status_code == 409

    no_reason = client.post(f"{BASE}/{entry['id']}/archive", headers=ORIGIN, json={"version": 2})
    assert no_reason.status_code == 422 and no_reason.json()["error"]["code"] == "REASON_REQUIRED"
    archived = client.post(
        f"{BASE}/{entry['id']}/archive",
        headers=ORIGIN,
        json={"version": 2, "reason": "Duplikat faktury"},
    )
    assert archived.status_code == 200
    assert archived.json()["archived"]["reason"] == "Duplikat faktury"
    # Archived entries leave the list and the sums; they stay readable on their own list.
    assert listing(client, vehicle)["total"] == 0 and listing(client, vehicle)["totals"] == []
    assert listing(client, vehicle, archived=True)["items"][0]["id"] == entry["id"]
    locked = client.patch(
        f"{BASE}/{entry['id']}", headers=ORIGIN, json={"version": 3, "amount": "1"}
    )
    assert locked.status_code == 409 and locked.json()["error"]["code"] == "ENTRY_ARCHIVED"
    restored = client.post(f"{BASE}/{entry['id']}/restore", headers=ORIGIN, json={"version": 3})
    assert restored.status_code == 200 and restored.json()["archived"] is None
    assert listing(client, vehicle)["totals"][0]["amount"] == "120.00"
    with app.state.sessions() as session:
        operations = session.scalars(
            select(AuditEvent.operation)
            .where(AuditEvent.entity_type == "maintenance_entry")
            .order_by(AuditEvent.occurred_at)
        ).all()
        assert operations == [
            "maintenance.entry_created",
            "maintenance.entry_updated",
            "maintenance.entry_archived",
            "maintenance.entry_restored",
        ]
        changes = session.scalar(
            select(AuditEvent.changes).where(AuditEvent.operation == "maintenance.entry_updated")
        )
        assert set(changes) >= {"amount", "workshop", "version"}


def test_an_oil_change_has_exactly_one_linked_entry(logged_in):
    app, client = logged_in
    vehicle = seed(app)
    day = (today() - timedelta(days=3)).isoformat()
    request_id = str(uuid4())
    body = {
        "version": 0,
        "request_id": request_id,
        "performed_day": day,
        "odometer_km": 111000,
        "scope": "oil",
    }
    url = f"/api/v1/maintenance/oil/{vehicle}/changes"
    assert client.post(url, headers=ORIGIN, json=body).status_code == 200
    # A retried confirmation does not create a second change nor a second entry.
    assert client.post(url, headers=ORIGIN, json=body).status_code == 200
    data = listing(client, vehicle)
    assert data["total"] == 1
    oil = data["items"][0]
    assert oil["category"] == "oil" and oil["oil_change_id"] and oil["odometer_km"] == 111000
    assert oil["performed_day"] == day and oil["amount"] is None
    # Cost and workshop can be added; the day and odometer come from the oil change.
    priced = client.patch(
        f"{BASE}/{oil['id']}",
        headers=ORIGIN,
        json={"version": oil["version"], "amount": "350", "currency": "PLN", "workshop": "ASO"},
    )
    assert priced.status_code == 200, priced.text
    read_only = client.patch(
        f"{BASE}/{oil['id']}",
        headers=ORIGIN,
        json={"version": priced.json()["version"], "odometer_km": 1},
    )
    assert read_only.status_code == 422
    assert read_only.json()["error"]["code"] == "OIL_ENTRY_READ_ONLY"
    blocked = client.post(
        f"{BASE}/{oil['id']}/archive",
        headers=ORIGIN,
        json={"version": priced.json()["version"], "reason": "x"},
    )
    assert blocked.status_code == 409 and blocked.json()["error"]["code"] == "OIL_ENTRY_LINKED"
    assert listing(client, vehicle, category="oil")["totals"] == [
        {"currency": "PLN", "amount": "350.00", "entries": 1}
    ]
    with app.state.sessions() as session:
        assert session.scalar(select(func.count()).select_from(MaintenanceEntry)) == 1


def test_roles_source_isolation_and_archived_vehicle(application):
    app, client = application
    vehicle = seed(app)
    foreign = seed(app, source="foreign")
    assert client.get(BASE, params={"vehicle_id": vehicle}).status_code == 401
    client.post(
        "/api/v1/auth/login",
        headers=ORIGIN,
        json={"username": "test-user", "password": "synthetic-test-password"},
    )
    assert create(client, foreign).status_code == 404
    assert client.get(BASE, params={"vehicle_id": foreign}).status_code == 404
    assert client.post(BASE, json={"vehicle_id": vehicle}).status_code in (403, 422)
    entry = create(client, vehicle).json()
    with app.state.sessions() as session:
        session.scalar(select(User)).role = "viewer"
        session.commit()
    assert listing(client, vehicle)["total"] == 1
    assert create(client, vehicle).status_code == 403
    assert (
        client.patch(
            f"{BASE}/{entry['id']}", headers=ORIGIN, json={"version": 1, "workshop": "x"}
        ).status_code
        == 403
    )
    with app.state.sessions() as session:
        session.scalar(select(User)).role = "editor"
        car = session.get(Vehicle, UUID(vehicle))
        car.archived, car.archived_at = True, datetime.now(UTC)
        session.commit()
    archived = create(client, vehicle)
    assert archived.status_code == 409 and archived.json()["error"]["code"] == "VEHICLE_ARCHIVED"


def test_service_document_upload_list_download_and_delete(tmp_path):
    from tests.test_vehicle_documents import make_pdf

    db_file = tmp_path / "service.sqlite"
    engine = create_engine(f"sqlite:///{db_file}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    settings = Settings(
        database_url=f"sqlite:///{db_file}",
        webfleet_account="account-alpha",
        upload_storage_dir=str(tmp_path / "private_uploads"),
        upload_max_file_bytes=64 * 1024,
        upload_max_files_per_kind=2,
    )
    app = create_app(settings, engine=engine)
    with app.state.sessions() as session:
        session.add(
            User(
                username="editor-one",
                display_name="Edytor Jeden",
                role="editor",
                password_hash=password_hasher.hash("synthetic-editor-pass"),
            )
        )
        car = Vehicle(source_account=account_key("account-alpha"), external_uid="s-1", name="A")
        session.add(car)
        session.commit()
        vehicle = str(car.id)
    with TestClient(app) as client:
        client.post(
            "/api/v1/auth/login",
            headers=ORIGIN,
            json={"username": "editor-one", "password": "synthetic-editor-pass"},
        )
        entry = create(client, vehicle, amount="99.99", currency="PLN").json()
        url = f"{BASE}/{entry['id']}/attachments"
        uploaded = client.post(
            url, headers=ORIGIN, files={"file": ("faktura.pdf", make_pdf(), "application/pdf")}
        )
        assert uploaded.status_code == 201, uploaded.text
        item = uploaded.json()
        assert item["name"] == "faktura.pdf" and item["mime_type"] == "application/pdf"
        listed = listing(client, vehicle)["items"][0]["attachments"]
        assert [file["id"] for file in listed] == [item["id"]]
        # The file is not a vehicle document (inspection/insurance list stays clean).
        docs = client.get(f"/api/v1/fleet/vehicles/{vehicle}/documents").json()
        assert all(doc["id"] != item["id"] for doc in docs["items"])
        content = client.get(f"{url}/{item['id']}/content")
        assert content.status_code in (200, 409)
        if content.status_code == 200:
            assert content.content.startswith(b"%PDF-")
        bad = client.post(
            url, headers=ORIGIN, files={"file": ("x.exe", b"MZ" + b"0" * 100, "application/pdf")}
        )
        assert bad.status_code == 422
        client.post(url, headers=ORIGIN, files={"file": ("b.pdf", make_pdf(), "application/pdf")})
        full = client.post(
            url, headers=ORIGIN, files={"file": ("c.pdf", make_pdf(), "application/pdf")}
        )
        assert full.status_code == 409 and full.json()["error"]["code"] == "DOCUMENT_LIMIT_REACHED"
        assert client.delete(f"{url}/{item['id']}", headers=ORIGIN).json() == {"ok": True}
        assert len(listing(client, vehicle)["items"][0]["attachments"]) == 1
        assert client.get(f"{url}/{item['id']}/content").status_code == 404
    with app.state.sessions() as session:
        assert Decimal("99.99") == session.scalar(select(MaintenanceEntry.amount))


def test_postgres_downgrade_refuses_to_drop_maintenance_data():
    """Review of #310: rolling back 0026 never deletes local entries, costs or documents."""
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
    source = account_key(f"service-pg-{uuid4().hex}")
    try:
        with Session(engine) as session:
            car = Vehicle(source_account=source, external_uid="srv-pg", name="Serwis PG")
            session.add(car)
            session.flush()
            now = datetime.now(UTC)
            session.add(
                MaintenanceEntry(
                    vehicle_id=car.id,
                    category="repair",
                    performed_day=date(2026, 11, 3),
                    description="Wymiana klocków",
                    amount=Decimal("450.50"),
                    currency="PLN",
                    version=1,
                    created_at=now,
                    updated_at=now,
                )
            )
            session.commit()
            car_id = car.id
        blocked = migrate("downgrade", "0025_merge_trip_file_fuel_photos")
        assert blocked.returncode != 0
        assert "SCRUM-92" in (blocked.stderr + blocked.stdout)
        with Session(engine) as session:
            kept = session.scalar(
                select(MaintenanceEntry).where(MaintenanceEntry.vehicle_id == car_id)
            )
            assert kept is not None and kept.amount == Decimal("450.50")
    finally:
        with Session(engine) as session:
            for entry in session.scalars(
                select(MaintenanceEntry)
                .join(Vehicle, Vehicle.id == MaintenanceEntry.vehicle_id)
                .where(Vehicle.source_account == source)
            ):
                session.delete(entry)
            for vehicle in session.scalars(select(Vehicle).where(Vehicle.source_account == source)):
                session.delete(vehicle)
            session.commit()
        engine.dispose()


def test_review_currency_list_and_archived_vehicle_is_read_only(logged_in):
    """Review of #310: unknown currency codes are refused; archived vehicles are read-only."""
    app, client = logged_in
    vehicle = seed(app)
    assert create(client, vehicle, amount="10", currency="ZZZ").status_code == 422
    entry = create(client, vehicle, amount="10", currency="chf").json()
    assert entry["currency"] == "CHF"
    with app.state.sessions() as session:
        car = session.get(Vehicle, UUID(vehicle))
        car.archived, car.archived_at = True, datetime.now(UTC)
        session.commit()
    edited = client.patch(
        f"{BASE}/{entry['id']}", headers=ORIGIN, json={"version": 1, "workshop": "X"}
    )
    assert edited.status_code == 409 and edited.json()["error"]["code"] == "VEHICLE_ARCHIVED"
    archived = client.post(
        f"{BASE}/{entry['id']}/archive", headers=ORIGIN, json={"version": 1, "reason": "x"}
    )
    assert archived.status_code == 409 and archived.json()["error"]["code"] == "VEHICLE_ARCHIVED"
    assert listing(client, vehicle)["total"] == 1  # still readable


def test_review_link_source_moves_oil_history_entries_and_documents(logged_in):
    """Review of #310: merging vehicles keeps oil changes, their entries and invoices together."""
    from app.modules.fleet.documents import VehicleAttachment
    from app.modules.maintenance.models import OilChange, OilPlan

    app, client = logged_in
    source = account_key(app.state.settings.webfleet_account)
    with app.state.sessions() as session:
        webfleet = Vehicle(
            source_account=source, external_uid="wf-merge", name="Źródło", license_plate="SYN MRG"
        )
        session.add(webfleet)
        session.commit()
        source_id = str(webfleet.id)
    day = (today() - timedelta(days=5)).isoformat()
    url = f"/api/v1/maintenance/oil/{source_id}/changes"
    body = {"version": 0, "request_id": str(uuid4()), "performed_day": day, "odometer_km": 50000}
    assert client.post(url, headers=ORIGIN, json={**body, "scope": "oil"}).status_code == 200
    oil = listing(client, source_id)["items"][0]
    repair = create(client, source_id, amount="200", currency="PLN").json()
    now = datetime.now(UTC)
    with app.state.sessions() as session:
        session.add(
            VehicleAttachment(
                vehicle_id=UUID(source_id),
                kind="service_document",
                maintenance_entry_id=UUID(repair["id"]),
                original_name="faktura.pdf",
                mime_type="application/pdf",
                size_bytes=10,
                sha256="0" * 64,
                scan_status="clean",
                version=1,
                created_at=now,
                updated_at=now,
            )
        )
        session.commit()
    manual = client.post(
        "/api/v1/fleet/vehicles",
        headers=ORIGIN,
        json={"name": "Ręczny", "license_plate": "SYN MRG", "allow_source_duplicate": True},
    ).json()
    linked = client.post(
        f"/api/v1/fleet/vehicles/{manual['id']}/link-source",
        headers=ORIGIN,
        json={"source_vehicle_id": source_id, "card_version": manual["card_version"]},
    )
    assert linked.status_code == 200, linked.text
    moved = listing(client, manual["id"])
    assert {item["id"] for item in moved["items"]} == {oil["id"], repair["id"]}
    invoice = next(item for item in moved["items"] if item["id"] == repair["id"])
    assert [file["name"] for file in invoice["attachments"]] == ["faktura.pdf"]
    with app.state.sessions() as session:
        assert session.scalar(select(func.count()).select_from(OilChange)) == 1
        change = session.scalar(select(OilChange))
        assert str(change.vehicle_id) == manual["id"]
        plan = session.get(OilPlan, UUID(manual["id"]))
        assert plan is not None and plan.last_day.isoformat() == day
        file = session.scalar(select(VehicleAttachment))
        assert str(file.vehicle_id) == manual["id"]


def test_review_link_source_refuses_two_oil_changes_on_the_same_day(logged_in):
    app, client = logged_in
    source = account_key(app.state.settings.webfleet_account)
    with app.state.sessions() as session:
        webfleet = Vehicle(
            source_account=source, external_uid="wf-same", name="Źródło", license_plate="SYN SAME"
        )
        session.add(webfleet)
        session.commit()
        source_id = str(webfleet.id)
    manual = client.post(
        "/api/v1/fleet/vehicles",
        headers=ORIGIN,
        json={"name": "Ręczny", "license_plate": "SYN SAME", "allow_source_duplicate": True},
    ).json()
    day = (today() - timedelta(days=2)).isoformat()
    for identity in (source_id, manual["id"]):
        response = client.post(
            f"/api/v1/maintenance/oil/{identity}/changes",
            headers=ORIGIN,
            json={
                "version": 0,
                "request_id": str(uuid4()),
                "performed_day": day,
                "odometer_km": 1000,
                "scope": "oil",
            },
        )
        assert response.status_code == 200
    card = client.get(f"/api/v1/fleet/vehicles/{manual['id']}/documents").json()["card_version"]
    linked = client.post(
        f"/api/v1/fleet/vehicles/{manual['id']}/link-source",
        headers=ORIGIN,
        json={"source_vehicle_id": source_id, "card_version": card},
    )
    assert linked.status_code == 409 and linked.json()["error"]["code"] == "LINK_CONFLICT"
    assert listing(client, source_id)["total"] == 1 and listing(client, manual["id"])["total"] == 1


def test_postgres_service_document_must_match_its_entry_vehicle():
    """Review of #310: the database itself ties a service document to an entry of its vehicle."""
    url = os.environ.get("TEST_DATABASE_URL")
    if not url:
        pytest.skip("Requires an isolated PostgreSQL database")
    from sqlalchemy.exc import IntegrityError

    from app.modules.fleet.documents import VehicleAttachment

    parsed = make_url(url)
    assert parsed.host in ("127.0.0.1", "localhost")
    assert parsed.database.startswith("fleet_flow_test")
    upgrade = subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        env={**os.environ, "DATABASE_URL": url, "SYNC_ENABLED": "false"},
        capture_output=True,
        text=True,
    )
    assert upgrade.returncode == 0, upgrade.stderr
    engine = create_engine(url)
    source = account_key(f"fk-pg-{uuid4().hex}")
    now = datetime.now(UTC)

    def document(vehicle_id, entry_id):
        return VehicleAttachment(
            vehicle_id=vehicle_id,
            kind="service_document",
            maintenance_entry_id=entry_id,
            original_name="f.pdf",
            mime_type="application/pdf",
            size_bytes=1,
            sha256="0" * 64,
            scan_status="clean",
            version=1,
            created_at=now,
            updated_at=now,
        )

    try:
        with Session(engine) as session:
            first = Vehicle(source_account=source, external_uid="a", name="A")
            second = Vehicle(source_account=source, external_uid="b", name="B")
            session.add_all([first, second])
            session.flush()
            entry = MaintenanceEntry(
                vehicle_id=first.id,
                category="repair",
                performed_day=date(2026, 11, 3),
                description="x",
                version=1,
                created_at=now,
                updated_at=now,
            )
            session.add(entry)
            session.commit()
            ids = (first.id, second.id, entry.id)
        for vehicle_id, entry_id in ((ids[1], ids[2]), (ids[0], None)):
            with Session(engine) as session:
                session.add(document(vehicle_id, entry_id))
                with pytest.raises(IntegrityError):
                    session.commit()
        # Moving the entry moves its file (ON UPDATE CASCADE).
        with Session(engine) as session:
            session.add(document(ids[0], ids[2]))
            session.commit()
            session.get(MaintenanceEntry, ids[2]).vehicle_id = ids[1]
            session.commit()
            moved = session.scalar(
                select(VehicleAttachment).where(VehicleAttachment.maintenance_entry_id == ids[2])
            )
            assert moved.vehicle_id == ids[1]
    finally:
        with Session(engine) as session:
            vehicles = select(Vehicle.id).where(Vehicle.source_account == source)
            session.execute(
                VehicleAttachment.__table__.delete().where(
                    VehicleAttachment.vehicle_id.in_(vehicles)
                )
            )
            session.execute(
                MaintenanceEntry.__table__.delete().where(MaintenanceEntry.vehicle_id.in_(vehicles))
            )
            session.execute(Vehicle.__table__.delete().where(Vehicle.source_account == source))
            session.commit()
        engine.dispose()
