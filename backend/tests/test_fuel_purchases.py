from datetime import datetime
from io import BytesIO
from pathlib import Path
from uuid import uuid4

import pytest
from openpyxl import Workbook
from sqlalchemy import func, select

from app.modules.auth.models import User
from app.modules.fleet.sync import account_key
from app.modules.fuel_cards.models import FuelPurchase
from app.modules.fuel_cards.purchase_import import commit, plan
from app.modules.fuel_cards.purchase_parser import normalize, parse

HEADERS = [
    "Nr karty",
    "Nr rejestracyjny",
    "Artykuł",
    "Ilość",
    "Jednostka",
    "Kwota",
    "Nr SLIP",
    "Nazwa stacji paliw",
    "Data transakcji",
    "Waluta",
    "Znak",
    "Kwota zafakturowana",
]
ROW = [
    "0000000000001234",
    "SYN12345",
    "EVO Diesel",
    10,
    "L",
    65,
    "SYN-SLIP-1",
    "Synthetic station",
    datetime(2026, 1, 5, 9),
    "PLN",
    "+",
    63,
]
ORIGIN = {"Origin": "http://127.0.0.1:5173"}


def mol(values=None):
    book = Workbook()
    book.active.append(HEADERS)
    for row in values or [ROW]:
        book.active.append(row)
    output = BytesIO()
    book.save(output)
    return output.getvalue()


def test_supplier_formats_amounts_categories_refunds_and_formula_rejection():
    rows = parse(mol(), "MOL")
    assert rows[0]["facts"]["amount"] == "65"
    assert rows[0]["facts"]["billed_amount"] == "63"
    assert rows[0]["facts"]["amount_basis"] == "source_unspecified"
    assert "0000000000001234" not in str(rows)
    changed = ROW.copy()
    changed[2], changed[4], changed[10] = "AdBlue", "L", "-"
    refund = parse(mol([changed]), "MOL")[0]
    assert refund["facts"]["quantity"] == "-10" and refund["facts"]["category"] == "adblue"
    assert refund["key"] != rows[0]["key"]
    formula = ROW.copy()
    formula[3] = "=1+1"
    with pytest.raises(ValueError, match="FORMULA_NOT_ALLOWED"):
        parse(mol([formula]), "MOL")
    orlen = Path(__file__).parent / "fixtures/orlen-purchases-synthetic.xls"
    with pytest.raises(ValueError, match="CONFIRM_ORLEN_PLN_GROSS"):
        parse(orlen.read_bytes(), "ORLEN")
    purchases = parse(orlen.read_bytes(), "ORLEN", orlen_pln_gross=True)
    assert len(purchases) == 2
    assert purchases[0]["facts"]["currency"] == "PLN"
    assert purchases[0]["facts"]["amount_basis"] == "gross"
    assert purchases[1]["facts"]["category"] == "other" and purchases[1]["facts"]["unit"] == "SZT"


def test_multiplicity_overlap_and_explicit_mapping_atomic_idempotency(logged_in):
    app, client = logged_in
    source = account_key(app.state.settings.webfleet_account)
    result = client.post(
        "/api/v1/fuel-cards",
        headers=ORIGIN,
        json={
            "request_id": str(uuid4()),
            "identifier": "synthetic-card",
            "operator": "MOL",
            "last_four": "1234",
        },
    )
    assert result.status_code == 201
    card_id = result.json()["id"]
    rows = parse(mol([ROW, ROW]), "MOL")
    assert rows[0]["key"] != rows[1]["key"]
    with app.state.sessions() as session:
        actor = session.scalar(select(User).where(User.username == "test-user"))
        initial = plan(session, source, rows * 2, {})
        assert initial["summary"]["unresolved_groups"] == 1
        mapping = {rows[0]["group"]: card_id}
        preview = plan(session, source, rows * 2, mapping)
        assert preview["summary"]["new"] == 2 and preview["summary"]["duplicates"] == 2
        with pytest.raises(ValueError, match="PREVIEW_CHANGED"):
            commit(session, source, rows, mapping, actor, "0" * 64)
        summary = commit(session, source, rows * 2, mapping, actor, preview["plan_sha256"])
        assert summary["new"] == 2
        session.commit()
        repeat = commit(session, source, rows * 2, mapping, actor, preview["plan_sha256"])
        session.commit()
        assert repeat["new"] == 0 and repeat["existing"] == 2
        assert session.scalar(select(func.count()).select_from(FuelPurchase)) == 2
    response = client.get(f"/api/v1/fuel-cards/{card_id}/purchases?page_size=1")
    assert response.status_code == 200 and response.json()["total"] == 2
    assert len(response.json()["items"]) == 1 and "source_key" not in response.text


def test_mapping_mismatch_and_changed_facts_block_without_overwriting(logged_in):
    app, client = logged_in
    source = account_key(app.state.settings.webfleet_account)
    ids = []
    for op in ["MOL", "ORLEN"]:
        result = client.post(
            "/api/v1/fuel-cards",
            headers=ORIGIN,
            json={
                "request_id": str(uuid4()),
                "identifier": op,
                "operator": op,
                "last_four": "1234",
            },
        )
        ids.append(result.json()["id"])
    rows = parse(mol(), "MOL")
    with app.state.sessions() as session:
        actor = session.scalar(select(User).where(User.username == "test-user"))
        with pytest.raises(ValueError, match="MAPPING_CARD_MISMATCH"):
            plan(session, source, rows, {rows[0]["group"]: ids[1]})
        mapping = {rows[0]["group"]: ids[0]}
        preview = plan(session, source, rows, mapping)
        commit(session, source, rows, mapping, actor, preview["plan_sha256"])
        session.commit()
        corrected = ROW.copy()
        corrected[5] = 77
        change = parse(mol([corrected]), "MOL")
        new = plan(session, source, change, mapping)
        assert new["summary"]["conflicts"] == 1
        with pytest.raises(ValueError, match="UNRESOLVED_IMPORT"):
            commit(session, source, change, mapping, actor, new["plan_sha256"])
        assert session.scalar(select(FuelPurchase)).facts["amount"] == "65"


def test_nonexistent_group_and_outside_source_mapping_are_rejected(logged_in):
    app, _ = logged_in
    rows = normalize([HEADERS, ROW], "MOL")
    with app.state.sessions() as session:
        source = account_key(app.state.settings.webfleet_account)
        with pytest.raises(ValueError, match="UNKNOWN_MAPPING_GROUP"):
            plan(session, source, rows, {"unknown": None})
        with pytest.raises(ValueError, match="MAPPING_OUTSIDE_SOURCE"):
            plan(session, source, rows, {rows[0]["group"]: str(uuid4())})
