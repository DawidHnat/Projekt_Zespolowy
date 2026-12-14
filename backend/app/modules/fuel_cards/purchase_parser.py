"""Read supplier exports without executing formulas or retaining full card numbers."""

import hashlib
import json
import re
from collections import Counter
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
from io import BytesIO
from zipfile import ZipFile
from zoneinfo import ZoneInfo

import openpyxl
import xlrd

WARSAW = ZoneInfo("Europe/Warsaw")
LIMIT = 5_000_000


def fingerprint(value):
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, ensure_ascii=False).encode()
    ).hexdigest()


def text(value):
    if value is None:
        return ""
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    result = str(value).strip()
    if len(result) > 500 or any(ord(c) < 32 for c in result):
        raise ValueError("INVALID_TEXT")
    return result


def number(value):
    try:
        result = Decimal(text(value).replace("\xa0", "").replace(" ", "").replace(",", "."))
        if not result.is_finite() or abs(result) > Decimal("9999999999"):
            raise InvalidOperation
        return result
    except InvalidOperation:
        raise ValueError("INVALID_NUMBER") from None


def parse(content, operator, *, orlen_pln_gross=False):
    if not content or len(content) > LIMIT:
        raise ValueError("IMPORT_LIMIT")
    if operator == "MOL":
        with ZipFile(BytesIO(content)) as archive:
            entries = archive.infolist()
            if len(entries) > 1000 or sum(e.file_size for e in entries) > 30_000_000:
                raise ValueError("IMPORT_LIMIT")
        book = openpyxl.load_workbook(BytesIO(content), read_only=True, data_only=False)
        try:
            sheet = book.active
            if (sheet.max_row and sheet.max_row > 50_001) or (
                sheet.max_column and sheet.max_column > 64
            ):
                raise ValueError("IMPORT_LIMIT")
            values = []
            for cells in sheet:
                if any(c.data_type == "f" for c in cells):
                    raise ValueError("FORMULA_NOT_ALLOWED")
                values.append([c.value for c in cells])
                if len(values) > 50_001:
                    raise ValueError("IMPORT_LIMIT")
        finally:
            book.close()
    elif operator == "ORLEN":
        if not orlen_pln_gross:
            raise ValueError("CONFIRM_ORLEN_PLN_GROSS")
        book = xlrd.open_workbook(file_contents=content, on_demand=True)
        try:
            sheet = book.sheet_by_index(0)
            if sheet.nrows > 50_001 or sheet.ncols > 64:
                raise ValueError("IMPORT_LIMIT")
            values = []
            for index in range(sheet.nrows):
                row = sheet.row_values(index)
                for column, kind in enumerate(sheet.row_types(index)):
                    if kind == xlrd.XL_CELL_DATE:
                        row[column] = xlrd.xldate_as_datetime(row[column], book.datemode)
                values.append(row)
        finally:
            book.release_resources()
    else:
        raise ValueError("UNKNOWN_OPERATOR")
    rows = normalize(values, operator)
    for row in rows:
        row["file_hash"] = hashlib.sha256(content).hexdigest()
    return rows


def normalize(values, operator):
    headers = [text(v) for v in values[0]]
    mapping = (
        {
            "card": "Nr karty",
            "plate": "Nr rejestracyjny",
            "product": "Artykuł",
            "quantity": "Ilość",
            "unit": "Jednostka",
            "amount": "Kwota",
            "id": "Nr SLIP",
            "station": "Nazwa stacji paliw",
        }
        if operator == "MOL"
        else {
            "card": "Numer karty",
            "plate": "Rejestracja",
            "product": "Nazwa produktu",
            "quantity": "Pobrana ilość",
            "unit": "JM",
            "amount": "Wartość transakcji",
            "id": "ID Transakcji",
            "station": "Miejscowość",
        }
    )
    required = set(mapping.values()) | {"Data transakcji"}
    required |= {"Waluta", "Znak", "Kwota zafakturowana"} if operator == "MOL" else set()
    if len(headers) != len(set(headers)) or not required <= set(headers):
        raise ValueError("INVALID_HEADERS")
    rows, counts = [], Counter()
    for index, cells in enumerate(values[1:], 2):
        if not any(v is not None and v != "" for v in cells):
            continue
        data = dict(zip(headers, cells, strict=True))
        timestamp = data["Data transakcji"]
        if not isinstance(timestamp, datetime) or timestamp.tzinfo is not None:
            raise ValueError("INVALID_DATE")
        # Reject ambiguous/nonexistent local clock readings instead of guessing DST.
        instant = timestamp.replace(tzinfo=WARSAW)
        if instant.utcoffset() != timestamp.replace(tzinfo=WARSAW, fold=1).utcoffset():
            raise ValueError("AMBIGUOUS_LOCAL_TIME")
        if timestamp.year != 2026:
            continue
        card = re.sub(r"\s", "", text(data[mapping["card"]]))
        if not re.fullmatch(r"\d{8,30}", card):
            raise ValueError("INVALID_CARD")
        plate = re.sub(r"[^\w]", "", text(data[mapping["plate"]])).casefold()
        group = fingerprint([operator, card, plate])
        product = text(data[mapping["product"]])
        unit = text(data[mapping["unit"]]).upper()
        quantity, amount = number(data[mapping["quantity"]]), number(data[mapping["amount"]])
        billed = number(data["Kwota zafakturowana"]) if operator == "MOL" else None
        if operator == "MOL":
            sign = text(data["Znak"])
            if sign not in {"+", "-"}:
                raise ValueError("INVALID_SIGN")
            if sign == "-":
                quantity, amount = -abs(quantity), -abs(amount)
                billed = -abs(billed)
        currency = text(data["Waluta"]).upper() if operator == "MOL" else "PLN"
        if not re.fullmatch(r"[A-Z]{3}", currency):
            raise ValueError("INVALID_CURRENCY")
        category = "other"
        if "adblue" in product.casefold():
            category = "adblue"
        elif unit == "L" and any(
            token in product.casefold() for token in ("diesel", "benzyna", "lpg", "efecta", "verva")
        ):
            category = "fuel"
        facts = {
            "operator": operator,
            "product": product,
            "category": category,
            "unit": unit,
            "quantity": str(quantity),
            "amount": str(amount),
            "billed_amount": str(billed) if billed is not None else None,
            "currency": currency,
            "amount_basis": "gross" if operator == "ORLEN" else "source_unspecified",
            "station": text(data[mapping["station"]]),
        }
        source_id = text(data[mapping["id"]])
        if not source_id:
            raise ValueError("MISSING_TRANSACTION_ID")
        base = (
            [operator, card, source_id, product, timestamp.isoformat(), text(data["Znak"])]
            if operator == "MOL"
            else [operator, card, source_id]
        )
        # A slip may legitimately have two identical lines. Keep their multiplicity;
        # repeated or overlapping exports resolve to the same set of occurrence keys.
        occurrence = fingerprint(base)
        counts[occurrence] += 1
        key = fingerprint([base, counts[occurrence]]) if operator == "MOL" else fingerprint(base)
        rows.append(
            {
                "key": key,
                "group": group,
                "last_four": card[-4:],
                "plate": plate,
                "occurred_at": instant.astimezone(UTC),
                "facts": facts,
                "row": index,
            }
        )
    return rows
