"""SCRUM-75: HTTP preview & commit API tests for MOL and ORLEN fuel purchase imports."""

from __future__ import annotations

import io
import json
from pathlib import Path
from uuid import uuid4

import openpyxl

from app.core.models import Vehicle
from app.modules.fleet.sync import account_key

ORIGIN = {"Origin": "http://127.0.0.1:5173"}
ORLEN_FIXTURE = Path(__file__).resolve().parent / "fixtures" / "orlen-purchases-synthetic.xls"


def _make_mol_xlsx(rows: list[list[object]]) -> bytes:
    wb = openpyxl.Workbook()
    ws = wb.active
    for row in rows:
        ws.append(row)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def test_orlen_preview_manual_mapping_commit_and_deduplication(logged_in):
    app, client = logged_in
    source = account_key(app.state.settings.webfleet_account)
    with app.state.sessions() as session:
        v = Vehicle(
            source_account=source,
            external_uid="scrum75-v1",
            name="Bus 75",
            license_plate="GD 12345",
            active=True,
        )
        session.add(v)
        session.commit()
        vehicle_id = str(v.id)

    card_res = client.post(
        "/api/v1/fuel-cards",
        headers=ORIGIN,
        json={
            "request_id": str(uuid4()),
            "identifier": "synthetic-orlen-card",
            "name": "Karta Orlen 75",
            "operator": "ORLEN",
            "last_four": "4321",
            "status": "active",
            "kind": "vehicle",
            "vehicle_id": vehicle_id,
        },
    )
    assert card_res.status_code == 201
    card_id = card_res.json()["id"]

    orlen_bytes = ORLEN_FIXTURE.read_bytes()

    # 1. Missing ORLEN PLN gross confirmation -> 422
    r_missing = client.post(
        "/api/v1/fuel-cards/purchases/import/preview",
        headers=ORIGIN,
        files={"file": ("orlen.xls", orlen_bytes, "application/vnd.ms-excel")},
        data={"operator": "ORLEN", "orlen_pln_gross": "false"},
    )
    assert r_missing.status_code == 422
    assert r_missing.json()["error"]["code"] == "CONFIRM_ORLEN_PLN_GROSS"

    # 2. Preview without mapping -> returns groups & plan_sha256 without DB writes
    r_prev = client.post(
        "/api/v1/fuel-cards/purchases/import/preview",
        headers=ORIGIN,
        files={"file": ("orlen.xls", orlen_bytes, "application/vnd.ms-excel")},
        data={"operator": "ORLEN", "orlen_pln_gross": "true"},
    )
    assert r_prev.status_code == 200
    prev_body = r_prev.json()
    assert prev_body["operator"] == "ORLEN"
    assert prev_body["summary"]["input_rows"] > 0
    assert prev_body["summary"]["unresolved_groups"] > 0
    assert len(prev_body["preview_rows"]) > 0

    # 3. Commit with unresolved groups -> 409 UNRESOLVED_IMPORT
    r_blocked = client.post(
        "/api/v1/fuel-cards/purchases/import/commit",
        headers=ORIGIN,
        files={"file": ("orlen.xls", orlen_bytes, "application/vnd.ms-excel")},
        data={
            "operator": "ORLEN",
            "orlen_pln_gross": "true",
            "expected_plan_sha256": prev_body["plan_sha256"],
        },
    )
    assert r_blocked.status_code == 409
    assert r_blocked.json()["error"]["code"] == "UNRESOLVED_IMPORT"

    # 4. Resolve groups explicitly (assign matching last_four or skip), preview again, then commit
    mapping = {}
    for g in prev_body["groups"]:
        mapping[g["group"]] = card_id if g["last_four"] == "4321" else None

    r_prev2 = client.post(
        "/api/v1/fuel-cards/purchases/import/preview",
        headers=ORIGIN,
        files={"file": ("orlen.xls", orlen_bytes, "application/vnd.ms-excel")},
        data={
            "operator": "ORLEN",
            "orlen_pln_gross": "true",
            "mapping": json.dumps(mapping),
        },
    )
    assert r_prev2.status_code == 200
    prev2 = r_prev2.json()
    assert prev2["summary"]["unresolved_groups"] == 0

    r_commit = client.post(
        "/api/v1/fuel-cards/purchases/import/commit",
        headers=ORIGIN,
        files={"file": ("orlen.xls", orlen_bytes, "application/vnd.ms-excel")},
        data={
            "operator": "ORLEN",
            "orlen_pln_gross": "true",
            "mapping": json.dumps(mapping),
            "expected_plan_sha256": prev2["plan_sha256"],
        },
    )
    assert r_commit.status_code == 201

    # 5. Re-uploading the exact same file deduplicates (new == 0)
    r_reprev = client.post(
        "/api/v1/fuel-cards/purchases/import/preview",
        headers=ORIGIN,
        files={"file": ("orlen.xls", orlen_bytes, "application/vnd.ms-excel")},
        data={
            "operator": "ORLEN",
            "orlen_pln_gross": "true",
            "mapping": json.dumps(mapping),
        },
    )
    assert r_reprev.status_code == 200
    assert r_reprev.json()["summary"]["new"] == 0


def test_mol_formula_injection_is_rejected(logged_in):
    _, client = logged_in
    xlsx = _make_mol_xlsx(
        [
            ["Data", "Numer karty", "Produkt", "Ilość", "Kwota"],
            ["2026-12-01", "****1234", "=CMD|' /C calc'!A0", "10", "50"],
        ]
    )
    res = client.post(
        "/api/v1/fuel-cards/purchases/import/preview",
        headers=ORIGIN,
        files={
            "file": (
                "mol.xlsx",
                xlsx,
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
        data={"operator": "MOL"},
    )
    assert res.status_code == 422
    assert res.json()["error"]["code"] == "FORMULA_NOT_ALLOWED"
