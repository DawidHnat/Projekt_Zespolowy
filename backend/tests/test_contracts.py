"""SCRUM-108: validate real synthetic API responses against the one SCRUM-36 source."""

import base64
import copy
import json
import struct
import zlib
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

import pytest
from jsonschema import Draft202012Validator, FormatChecker, ValidationError
from referencing import Registry
from referencing.exceptions import NoSuchResource
from sqlalchemy import select

from app.core.models import Driver, Measurement, SyncState, Vehicle
from app.modules.analytics.models import Alert, Rule
from app.modules.auth.models import PasswordReset, User
from app.modules.auth.service import digest
from app.modules.fleet.documents import SyntheticMalwareScanner
from app.modules.fleet.sync import account_key
from app.modules.trips.models import Trip

CONTRACT = json.loads(
    (Path(__file__).resolve().parents[2] / "contracts/api-design.json").read_text()
)
OPERATIONS = {
    (op["method"], op["path"]): op
    for op in CONTRACT["operations"]
    if op["implementation_status"] == "implemented"
}
ORIGIN = {"Origin": "http://127.0.0.1:5173"}
FORMATS = FormatChecker()


@FORMATS.checks("date-time", raises=(ValueError, TypeError))
def utc_datetime(value):
    if not isinstance(value, str):
        return True
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    return parsed.tzinfo is not None and parsed.utcoffset() == timedelta(0)


@FORMATS.checks("uuid", raises=(ValueError, TypeError, AttributeError))
def uuid_string(value):
    return not isinstance(value, str) or str(UUID(value)) == value.lower()


def reject_remote_schema(uri):
    raise NoSuchResource(ref=uri)


def validator(reference):
    schema = {"$schema": CONTRACT["$schema"], "$defs": CONTRACT["$defs"], **reference}
    return Draft202012Validator(
        schema, format_checker=FORMATS, registry=Registry(retrieve=reject_remote_schema)
    )


def validate_response(method, path, response, expected=200):
    assert response.status_code == expected, (method, path, response.status_code)
    validator(OPERATIONS[method, path]["response_schema"]).validate(response.json())
    return response.json()


def validate_error(response, expected, code):
    assert response.status_code == expected
    validator({"$ref": "#/$defs/Error"}).validate(response.json())
    assert response.json()["error"]["code"] == code


def seed_contract(app):
    now = datetime.now(UTC)
    with app.state.sessions() as session:
        source = account_key(app.state.settings.webfleet_account)
        session.add(SyncState(source_account=source, last_success_at=now))
        driver = Driver(display_name="Syntetyczny kierowca kontraktu")
        session.add(driver)
        session.flush()
        vehicle = Vehicle(
            source_account=source,
            external_uid="contract-private-id",
            name="Kontrakt",
            number="SYN-1",
            driver_id=driver.id,
        )
        missing = Vehicle(source_account=source, external_uid="contract-no-gps", name="Bez GPS")
        session.add_all([vehicle, missing])
        session.flush()
        session.add(
            Measurement(
                vehicle_id=vehicle.id,
                latitude=0,
                longitude=0,
                gps_quality="A",
                standing_still=True,
                position_at=now,
                received_at=now,
                odometer_km=Decimal("1234.5"),
            )
        )
        trip = Trip(
            vehicle_id=vehicle.id,
            external_uid="contract-trip",
            start_at=now - timedelta(minutes=30),
            end_at=now - timedelta(minutes=20),
            distance_km=Decimal("12.5"),
        )
        rule = Rule(source_account=source, threshold_km=Decimal("10.0"), vehicle_id=vehicle.id)
        session.add_all([trip, rule])
        session.flush()
        alert = Alert(
            rule_id=rule.id,
            vehicle_id=vehicle.id,
            occurred_at=now,
            created_at=now,
            event_day=now.astimezone(ZoneInfo("Europe/Warsaw")).date(),
            threshold_km=Decimal("10.0"),
            distance_km=Decimal("12.5"),
        )
        session.add(alert)
        session.flush()
        identities = str(vehicle.id), str(trip.id), str(rule.id), str(alert.id)
        session.commit()
    return identities, now


@pytest.mark.parametrize("key", OPERATIONS)
def test_canonical_examples_match_the_same_response_schemas(key):
    operation = OPERATIONS[key]
    Draft202012Validator.check_schema({"$defs": CONTRACT["$defs"]})
    validator(operation["response_schema"]).validate(operation["response_example"])
    if "error_example" in operation:
        validator(operation["error_schema"]).validate(operation["error_example"]["body"])


def test_every_implemented_operation_has_a_real_success_response(logged_in, monkeypatch):
    app, client = logged_in

    # Even an accidental fixture change cannot call live SMTP from this suite.
    smtp_calls = []

    def no_smtp(*args, **kwargs):
        smtp_calls.append(True)
        raise AssertionError("Contract suite must not call SMTP")

    monkeypatch.setattr("app.modules.auth.reset.send_password_reset", no_smtp)
    (vehicle, trip, rule, alert), now = seed_contract(app)
    seen = set()

    def check(method, path, actual=None, expected=200, **options):
        merged_headers = {**ORIGIN, **options.pop("headers", {})}
        response = client.request(
            method, "/api/v1" + (actual or path), headers=merged_headers, **options
        )
        seen.add((method, path))
        return validate_response(method, path, response, expected)

    check(
        "POST", "/auth/login", json={"username": "test-user", "password": "synthetic-test-password"}
    )
    check("GET", "/auth/me")
    metrics_payload = check("GET", "/observability/metrics")
    assert metrics_payload["api_up"] == 1
    assert metrics_payload["backup"]["status"] == "not_configured"
    assert check("GET", "/fleet/refresh")["enabled"] is False
    assert check("POST", "/fleet/refresh")["result"] == "disabled"
    order = check("GET", "/fleet/vehicle-order")
    assert order["editable"] and len(order["ids"]) == 2
    payload = check("GET", "/fleet/vehicles")
    assert payload["total"] == 2
    assert "contract-private-id" not in json.dumps(payload)
    assert any(item["latitude"] is None for item in payload["items"])
    detail = check("GET", "/fleet/vehicles/{id}", f"/fleet/vehicles/{vehicle}")
    assert detail["latitude"] == detail["longitude"] == 0
    assert detail["odometer_km"] == 1234.5 and detail["speed_kmh"] is None
    card = check(
        "PATCH",
        "/fleet/vehicles/{id}",
        f"/fleet/vehicles/{vehicle}",
        json={
            "card_version": detail["card_version"],
            "make": "Syntetyczna marka",
            "model": "Kontrakt",
            "year": 2026,
        },
    )
    assert card["make"] == "Syntetyczna marka" and card["year"] == 2026
    archived = check(
        "POST",
        "/fleet/vehicles/{id}/archive",
        f"/fleet/vehicles/{vehicle}/archive",
        json={"card_version": card["card_version"], "reason": "Syntetyczne archiwum"},
    )
    assert archived["archived"] is True and archived["archive"]["reason"] == "Syntetyczne archiwum"
    restored = check(
        "POST",
        "/fleet/vehicles/{id}/restore",
        f"/fleet/vehicles/{vehicle}/restore",
        json={"card_version": archived["card_version"]},
    )
    assert restored["archived"] is False and restored["archive"] is None
    manual = check(
        "POST",
        "/fleet/vehicles",
        expected=201,
        json={
            "name": "Kontrakt ręczny",
            "license_plate": "SYN MAN 01",
            "fuel_type": "diesel",
            "inspection_due_on": "2027-05-10",
        },
    )
    assert manual["origin"] == "manual" and manual["latitude"] is None
    manual_odo = check(
        "PUT",
        "/fleet/vehicles/{id}/odometer",
        f"/fleet/vehicles/{manual['id']}/odometer",
        json={
            "card_version": manual["card_version"],
            "odometer_km": 15200.5,
            "recorded_on": "2026-11-25",
        },
    )
    assert manual_odo["manual_odometer_km"] == 15200.5 and manual_odo["odometer_km"] == 15200.5
    with app.state.sessions() as session:
        link_src = Vehicle(
            source_account=account_key(app.state.settings.webfleet_account),
            external_uid="contract-discovered-source",
            name="Wykryty w WEBFLEET",
            license_plate="SYN MAN 01",
        )
        session.add(link_src)
        session.commit()
        link_src_id = str(link_src.id)
    linked = check(
        "POST",
        "/fleet/vehicles/{id}/link-source",
        f"/fleet/vehicles/{manual['id']}/link-source",
        json={"card_version": manual_odo["card_version"], "source_vehicle_id": link_src_id},
    )
    assert linked["origin"] == "webfleet" and linked["id"] == manual["id"]
    app.state.malware_scanner = SyntheticMalwareScanner()

    def tiny_png(rgb=(40, 120, 200)):
        def chunk(tag, body):
            crc = zlib.crc32(tag + body) & 0xFFFFFFFF
            return struct.pack(">I", len(body)) + tag + body + struct.pack(">I", crc)

        ihdr = struct.pack(">IIBBBBB", 4, 4, 8, 2, 0, 0, 0)
        raw = b"".join(b"\x00" + bytes(rgb) * 4 for _ in range(4))
        return (
            b"\x89PNG\r\n\x1a\n"
            + chunk(b"IHDR", ihdr)
            + chunk(b"IDAT", zlib.compress(raw))
            + chunk(b"IEND", b"")
        )

    history = check(
        "GET",
        "/fleet/vehicles/{id}/assignments",
        f"/fleet/vehicles/{vehicle}/assignments?active=false",
    )
    assert history["page"] == 1 and history["page_size"] == 10
    docs_initial = check(
        "GET", "/fleet/vehicles/{id}/documents", f"/fleet/vehicles/{vehicle}/documents"
    )
    docs_dated = check(
        "PATCH",
        "/fleet/vehicles/{id}/documents/dates",
        f"/fleet/vehicles/{vehicle}/documents/dates",
        json={"card_version": docs_initial["card_version"], "inspection_due_on": "2027-08-01"},
    )
    assert docs_dated["inspection_due_on"] == "2027-08-01"
    from io import BytesIO

    from pypdf import PdfWriter

    pdf_writer = PdfWriter()
    pdf_writer.add_blank_page(width=200, height=200)
    pdf_buffer = BytesIO()
    pdf_writer.write(pdf_buffer)
    pdf_bytes = pdf_buffer.getvalue()
    uploaded_doc = check(
        "POST",
        "/fleet/vehicles/{id}/documents",
        f"/fleet/vehicles/{vehicle}/documents?kind=inspection",
        expected=201,
        content=pdf_bytes,
        headers={**ORIGIN, "Content-Type": "application/pdf", "X-Upload-Filename": "kontrakt.pdf"},
    )
    assert uploaded_doc["available"] is True and uploaded_doc["version"] == 1
    replaced_doc = check(
        "PUT",
        "/fleet/vehicles/{id}/documents/{document_id}",
        f"/fleet/vehicles/{vehicle}/documents/{uploaded_doc['id']}",
        content=tiny_png(),
        headers={**ORIGIN, "Content-Type": "image/png", "X-Upload-Filename": "kontrakt.png"},
    )
    assert replaced_doc["version"] == 2 and replaced_doc["mime_type"] == "image/png"
    check(
        "DELETE",
        "/fleet/vehicles/{id}/documents/{document_id}",
        f"/fleet/vehicles/{vehicle}/documents/{uploaded_doc['id']}",
    )
    photo_state = check(
        "PUT",
        "/fleet/vehicles/{id}/photo",
        f"/fleet/vehicles/{vehicle}/photo",
        content=tiny_png(),
        headers={**ORIGIN, "Content-Type": "image/png", "X-Upload-Filename": "auto.png"},
    )
    assert photo_state["available"] is True and photo_state["version"] == 1
    check("DELETE", "/fleet/vehicles/{id}/photo", f"/fleet/vehicles/{vehicle}/photo")
    check("GET", "/fleet/map")
    check("GET", "/fleet/summary")
    check(
        "GET",
        "/trips",
        params={
            "vehicle_id": vehicle,
            "from": (now - timedelta(hours=1)).isoformat(),
            "to": now.isoformat(),
            "page_size": 1,
        },
    )
    check(
        "GET",
        "/trips/stops",
        params={
            "vehicle_id": vehicle,
            "from": (now - timedelta(hours=1)).isoformat(),
            "to": now.isoformat(),
        },
    )
    day = now.astimezone(ZoneInfo("Europe/Warsaw")).date().isoformat()
    check("GET", "/trips/latest")
    mileage = check(
        "GET",
        "/trips/mileage",
        params={"vehicle_id": vehicle, "from_day": day, "through": day},
    )
    assert mileage["summary"]["missing_purpose"] == mileage["total"]
    check(
        "GET", "/analytics/usage", params={"vehicle_ids": vehicle, "from_day": day, "through": day}
    )
    detail = check("GET", "/trips/{id}", f"/trips/{trip}")
    assert detail["duration_seconds"] == 600 and detail["distance_km"] == 12.5
    # SCRUM-71: the monthly mileage log, a manual entry, its edit and exclusion.
    ledger = check("GET", "/trips/ledger", params={"month": day[:7]})
    assert ledger["total"] >= 1
    manual = check(
        "POST",
        "/trips/manual",
        expected=201,
        json={"vehicle_id": vehicle, "day": day, "start_label": "Biuro", "distance_km": "5"},
    )
    edited = check(
        "PATCH",
        "/trips/{id}/entry",
        f"/trips/{manual['id']}/entry",
        json={"version": manual["version"], "purpose": "Spotkanie"},
    )
    excluded = check(
        "POST",
        "/trips/{id}/exclude",
        f"/trips/{manual['id']}/exclude",
        json={"version": edited["version"], "reason": "Duplikat"},
    )
    check(
        "POST",
        "/trips/{id}/restore",
        f"/trips/{manual['id']}/restore",
        json={"version": excluded["version"]},
    )
    check("GET", "/trips/{id}/entry", f"/trips/{manual['id']}/entry")
    # SCRUM-72: one vehicle-month with an order version, then one keyboard step.
    vehicle_ledger = check("GET", "/trips/ledger", params={"month": day[:7], "vehicle_id": vehicle})
    listed = [item["id"] for item in vehicle_ledger["items"]]
    assert manual["id"] in listed and len(listed) >= 2
    check(
        "POST",
        "/trips/ledger/order",
        json={
            "vehicle_id": vehicle,
            "month": day[:7],
            "version": vehicle_ledger["order"]["version"],
            "trip_id": listed[-1],
            "step": -1,
        },
    )
    assert detail["annotation"]["updated_at"] is None and detail["geometry"] is None
    check(
        "PATCH",
        "/trips/{id}/annotation",
        f"/trips/{trip}/annotation",
        json={"version": 1, "purpose": "Cel syntetyczny"},
    )
    # Validate non-null author/timestamp as well as the initial empty annotation.
    check("GET", "/trips/{id}", f"/trips/{trip}")
    check(
        "POST",
        "/analytics/rules",
        expected=201,
        json={"type": "daily_distance_threshold", "threshold_km": 100.1, "vehicle_id": None},
    )
    check("GET", "/analytics/rules")
    check("PATCH", "/analytics/rules/{id}", f"/analytics/rules/{rule}", json={"active": False})
    check("GET", "/analytics/alerts")
    check(
        "PATCH",
        "/analytics/alerts/{id}/receipt",
        f"/analytics/alerts/{alert}/receipt",
        json={"read": True},
    )
    check("GET", "/analytics/alerts")
    check(
        "PATCH",
        "/analytics/alerts/{id}/receipt",
        f"/analytics/alerts/{alert}/receipt",
        json={"read": False},
    )
    # SCRUM-69: an OC date inside the window raises one deadline case for the vehicle.
    with app.state.sessions() as session:
        contract_vehicle = session.get(Vehicle, UUID(vehicle))
        contract_vehicle.insurance_due_on = (datetime.now(UTC) + timedelta(days=5)).date()
        session.commit()
    deadlines = check("GET", "/analytics/deadlines")
    assert deadlines["total"] == 1 and deadlines["summary"]["urgent"] == 1
    deadline = deadlines["items"][0]
    check(
        "PATCH",
        "/analytics/deadlines/{id}/receipt",
        f"/analytics/deadlines/{deadline['id']}/receipt",
        json={"read": True},
    )
    handled = check(
        "PATCH",
        "/analytics/deadlines/{id}",
        f"/analytics/deadlines/{deadline['id']}",
        json={"state": "done", "version": deadline["version"], "reason": "Polisa odnowiona"},
    )
    assert handled["resolution"] == "handled" and handled["read_at"]
    profile = check(
        "POST",
        "/drivers",
        expected=201,
        json={
            "phone": "+48 435 322 245",
            "first_name": "Jan",
            "last_name": "Kontrakt",
            "identifier": "contract-driver",
        },
    )
    driver_id = profile["id"]
    check(
        "PUT",
        "/drivers/{id}/photo",
        f"/drivers/{driver_id}/photo",
        content=tiny_png(),
        headers={"Content-Type": "image/png", "X-Upload-Filename": "driver.png"},
    )
    check("DELETE", "/drivers/{id}/photo", f"/drivers/{driver_id}/photo")
    check("GET", "/drivers/categories")
    check("GET", "/drivers/summary")
    check("GET", "/drivers")
    check("POST", "/drivers/search", json={"q": "Kontrakt"})
    check("GET", "/drivers/{id}", f"/drivers/{driver_id}")
    updated = check(
        "PATCH", "/drivers/{id}", f"/drivers/{driver_id}", json={"version": 1, "categories": ["B"]}
    )
    assigned = check(
        "POST",
        "/drivers/{id}/assignments",
        f"/drivers/{driver_id}/assignments",
        expected=201,
        json={"version": updated["version"], "vehicle_id": vehicle},
    )
    check("GET", "/drivers/{id}/assignments", f"/drivers/{driver_id}/assignments")
    check(
        "PATCH",
        "/drivers/{id}/assignments/{assignment_id}/close",
        f"/drivers/{driver_id}/assignments/{assigned['assignment']['id']}/close",
        json={"version": assigned["driver_version"]},
    )
    check("GET", "/maintenance/oil")
    check("GET", "/maintenance/oil/{vehicle_id}", f"/maintenance/oil/{vehicle}")
    check("GET", "/maintenance/oil/{vehicle_id}/history", f"/maintenance/oil/{vehicle}/history")
    check(
        "PUT",
        "/maintenance/oil/{vehicle_id}/interval",
        f"/maintenance/oil/{vehicle}/interval",
        json={"version": 0, "request_id": str(uuid4()), "interval_km": 10000, "interval_days": 365},
    )
    check(
        "POST",
        "/maintenance/oil/{vehicle_id}/changes",
        f"/maintenance/oil/{vehicle}/changes",
        json={
            "version": 1,
            "request_id": str(uuid4()),
            "performed_day": now.astimezone(ZoneInfo("Europe/Warsaw")).date().isoformat(),
            "odometer_km": 1200,
            "scope": "oil",
        },
    )
    # SCRUM-92: maintenance history; the oil change above already has its linked entry.
    service_day = now.astimezone(ZoneInfo("Europe/Warsaw")).date().isoformat()
    service = check(
        "POST",
        "/maintenance/entries",
        expected=201,
        json={
            "vehicle_id": vehicle,
            "category": "repair",
            "performed_day": service_day,
            "description": "Wymiana klocków",
            "amount": "450.50",
            "currency": "PLN",
        },
    )
    service = check(
        "PATCH",
        "/maintenance/entries/{id}",
        f"/maintenance/entries/{service['id']}",
        json={"version": service["version"], "workshop": "Serwis syntetyczny"},
    )
    service_file = check(
        "POST",
        "/maintenance/entries/{id}/attachments",
        f"/maintenance/entries/{service['id']}/attachments",
        expected=201,
        content=pdf_bytes,
        headers={**ORIGIN, "Content-Type": "application/pdf", "X-Upload-Filename": "faktura.pdf"},
    )
    assert service_file["available"] is True
    service_list = check("GET", "/maintenance/entries", params={"vehicle_id": vehicle})
    assert {item["category"] for item in service_list["items"]} >= {"repair", "oil"}
    check(
        "DELETE",
        "/maintenance/entries/{id}/attachments/{attachment_id}",
        f"/maintenance/entries/{service['id']}/attachments/{service_file['id']}",
    )
    archived_service = check(
        "POST",
        "/maintenance/entries/{id}/archive",
        f"/maintenance/entries/{service['id']}/archive",
        json={"version": service["version"], "reason": "Duplikat"},
    )
    check(
        "POST",
        "/maintenance/entries/{id}/restore",
        f"/maintenance/entries/{service['id']}/restore",
        json={"version": archived_service["version"]},
    )
    check("GET", "/trips/file-imports")
    audit_actors = check("GET", "/audit/actors")
    assert len(audit_actors["items"]) >= 1
    audit_events = check("GET", "/audit/events")
    assert audit_events["total"] >= 1
    import secrets
    from dataclasses import replace

    from cryptography.fernet import Fernet

    app.state.settings = replace(
        app.state.settings, fuel_pin_keys=(Fernet.generate_key().decode(),)
    )
    check("GET", "/fuel-cards/operators")
    created = check(
        "POST",
        "/fuel-cards",
        expected=201,
        json={
            "request_id": str(uuid4()),
            "identifier": "synthetic-contract-card",
            "operator": "MOL",
            "last_four": "0012",
            "vehicle_id": vehicle,
        },
    )
    identity = created["id"]
    check("GET", "/fuel-cards")
    check("GET", "/fuel-cards/{card_id}", f"/fuel-cards/{identity}")
    check(
        "PUT",
        "/fuel-cards/{card_id}",
        f"/fuel-cards/{identity}",
        json={
            "version": 1,
            "request_id": str(uuid4()),
            "identifier": "synthetic-contract-card",
            "operator": "MOL",
            "last_four": "0012",
            "vehicle_id": vehicle,
        },
    )
    check("GET", "/fuel-cards/{card_id}/assignments", f"/fuel-cards/{identity}/assignments")
    check("GET", "/fuel-cards/{card_id}/purchases", f"/fuel-cards/{identity}/purchases")
    pin_value = "".join(str(secrets.randbelow(10)) for _ in range(4))
    check(
        "PUT",
        "/fuel-cards/{card_id}/pin",
        f"/fuel-cards/{identity}/pin",
        json={"version": 2, "request_id": str(uuid4()), "pin": pin_value},
    )
    check("POST", "/fuel-cards/{card_id}/pin/reveal", f"/fuel-cards/{identity}/pin/reveal")
    check(
        "DELETE",
        "/fuel-cards/{card_id}/pin",
        f"/fuel-cards/{identity}/pin",
        json={"version": 3, "request_id": str(uuid4())},
    )
    check("GET", "/fuel-cards/{card_id}/access-log", f"/fuel-cards/{identity}/access-log")
    from test_trip_file_import import row, workbook

    upload = {
        "files": [base64.b64encode(workbook([row()])).decode()],
        "mapping": {"P01 - SYN 12345": vehicle},
    }
    plan = check("POST", "/trips/file-imports/preview", json=upload)
    check(
        "POST", "/trips/file-imports/commit", json={**upload, "expected_plan": plan["plan_sha256"]}
    )
    check("POST", "/auth/logout")
    check(
        "POST", "/auth/password/request", json={"username": "nonexistent-synthetic-contract-user"}
    )
    token = "synthetic-contract-reset-token"
    with app.state.sessions() as session:
        user = session.scalar(select(User).where(User.username == "test-user"))
        session.add(
            PasswordReset(
                token_hash=digest(token), user_id=user.id, expires_at=now + timedelta(minutes=10)
            )
        )
        session.commit()
    check(
        "POST",
        "/auth/password/confirm",
        json={"token": token, "password": "synthetic-new-contract-password"},
    )
    assert not smtp_calls
    assert seen == set(OPERATIONS), (
        "Add real response coverage when an operation becomes implemented"
    )


def test_auth_validation_conflict_and_dependency_errors_have_the_contract_shape(logged_in):
    app, client = logged_in
    validate_error(client.get("/api/v1/fleet/vehicles"), 503, "SOURCE_UNAVAILABLE")
    (vehicle, trip, _, _), now = seed_contract(app)
    validate_error(client.get("/api/v1/fleet/vehicles?page=0"), 422, "VALIDATION_ERROR")
    validate_error(client.get(f"/api/v1/trips/{uuid4()}"), 404, "NOT_FOUND")
    first = client.patch(
        f"/api/v1/trips/{trip}/annotation",
        headers=ORIGIN,
        json={"version": 1, "description": "Syntetyczna zmiana"},
    )
    assert first.status_code == 200
    validate_error(
        client.patch(
            f"/api/v1/trips/{trip}/annotation",
            headers=ORIGIN,
            json={"version": 1, "description": "Konflikt"},
        ),
        409,
        "VERSION_CONFLICT",
    )
    validate_error(
        client.patch(
            f"/api/v1/trips/{trip}/annotation",
            headers={"Origin": "https://untrusted.invalid"},
            json={"version": 2, "purpose": "Origin"},
        ),
        403,
        "FORBIDDEN",
    )
    with app.state.sessions() as session:
        user = session.scalar(select(User).where(User.username == "test-user"))
        user.role = "viewer"
        session.commit()
    validate_error(
        client.patch(
            f"/api/v1/trips/{trip}/annotation",
            headers=ORIGIN,
            json={"version": 2, "purpose": "Role"},
        ),
        403,
        "FORBIDDEN",
    )
    validate_error(
        client.post(
            "/api/v1/auth/password/confirm",
            headers=ORIGIN,
            json={
                "token": "synthetic-nonexistent-reset-token",
                "password": "synthetic-new-password",
            },
        ),
        400,
        "INVALID_RESET",
    )
    client.post("/api/v1/auth/logout", headers=ORIGIN)
    for path in (
        "/auth/me",
        "/fleet/vehicles",
        "/fleet/map",
        "/fleet/summary",
        f"/fleet/vehicles/{vehicle}",
        f"/trips/{trip}",
        "/analytics/rules",
        "/analytics/alerts",
        "/analytics/deadlines",
        "/audit/events",
        "/audit/actors",
    ):
        validate_error(client.get("/api/v1" + path), 401, "UNAUTHENTICATED")


def test_contract_rejects_breaking_changes_and_accepts_compatible_extensions():
    sample = copy.deepcopy(OPERATIONS["GET", "/fleet/vehicles"]["response_example"])
    check = validator({"$ref": "#/$defs/VehicleList"})
    for mutation in ("rename", "type", "remove"):
        changed = copy.deepcopy(sample)
        if mutation == "rename":
            changed["count"] = changed.pop("total")
        elif mutation == "type":
            changed["total"] = "1"
        else:
            del changed["total"]
        with pytest.raises(ValidationError):
            check.validate(changed)
    extended = {**sample, "optional_future_field": "synthetic"}
    check.validate(extended)
    for field, wrong in (
        ("id", "not-a-uuid"),
        ("latitude", 100),
        ("longitude", "0"),
        ("position_at", "2026-01-10T12:00:00"),
        ("is_stale", "false"),
    ):
        changed = copy.deepcopy(sample)
        changed["items"][0][field] = wrong
        with pytest.raises(ValidationError):
            check.validate(changed)
