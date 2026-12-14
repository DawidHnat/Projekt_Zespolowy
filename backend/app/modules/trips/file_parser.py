"""Bounded, read-only parsing of WEBFLEET's Polish trip spreadsheet (SCRUM-212)."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import UTC, datetime, time, timedelta
from decimal import Decimal, InvalidOperation
from hashlib import sha256
from io import BytesIO
from xml.etree.ElementTree import ParseError
from zipfile import BadZipFile, ZipFile

import defusedxml  # noqa: F401 -- required XML protection for openpyxl
from defusedxml.common import DefusedXmlException
from defusedxml.ElementTree import iterparse
from openpyxl import load_workbook

from app.modules.trips.service import WARSAW

HEADERS = (
    "Pojazd",
    "Dzień",
    "Czas rozpoczęcia",
    "Czas zakończenia",
    "Czas jazdy [h]",
    "Drogomierz rozpoczęcia [km]",
    "Drogomierz zakończenia [km]",
    "Odległość [km]",
    "Pozycja rozpoczęcia",
    "Pozycja zakończenia",
    "Kierowca",
)
MAX_FILES = 20
MAX_FILE_BYTES = 5_000_000
MAX_TOTAL_BYTES = 20_000_000
MAX_ROWS = 50_000


class ReportError(ValueError):
    """Only a safe error code; never include cell contents or filenames."""


@dataclass(frozen=True)
class FileRow:
    file: int
    row: int
    label: str
    start: datetime
    end: datetime
    distance: Decimal | None
    start_address: str | None
    end_address: str | None
    source_values: dict
    issues: tuple[str, ...]


@dataclass(frozen=True)
class ParsedReport:
    digest: str
    rows: tuple[FileRow, ...]
    errors: tuple[dict, ...]
    outside_year: int
    file_count: int
    input_rows: int


def _text(value, maximum=500):
    if value is None or value == "":
        return None
    if not isinstance(value, str) or len(value) > maximum:
        raise ReportError("INVALID_TEXT")
    if any((ord(c) < 32 and c not in "\r\n\t") or 0xD800 <= ord(c) <= 0xDFFF for c in value):
        raise ReportError("INVALID_TEXT")
    return value.strip() or None


def _number(value):
    if value is None or value == "":
        return None
    if isinstance(value, bool) or not isinstance(value, (str, int, float, Decimal)):
        raise ReportError("INVALID_NUMBER")
    try:
        result = Decimal(str(value).replace("\u00a0", "").replace(" ", "").replace(",", "."))
        if not result.is_finite() or abs(result) > Decimal("99999999999.999"):
            raise InvalidOperation
        return result
    except InvalidOperation:
        raise ReportError("INVALID_NUMBER") from None


def _candidates(day, clock):
    if isinstance(clock, datetime):
        clock = clock.time()
    if not isinstance(clock, time) or clock.tzinfo is not None:
        raise ReportError("INVALID_TIME")
    naive = datetime.combine(day, clock)
    values = set()
    for fold in (0, 1):
        candidate = naive.replace(tzinfo=WARSAW, fold=fold).astimezone(UTC)
        if candidate.astimezone(WARSAW).replace(tzinfo=None) == naive:
            values.add(candidate)
    if not values:
        raise ReportError("NONEXISTENT_LOCAL_TIME")
    return values


def _times(day, start, end, driving):
    if not isinstance(start, time) or not isinstance(end, time):
        raise ReportError("INVALID_TIME")
    final_days = [day + timedelta(days=int(end == start and driving >= 86400))]
    if end < start:
        # A backwards wall clock can also be the autumn DST fold, not midnight.
        final_days = [day, day + timedelta(days=1)]
    pairs = [
        (a, b)
        for final_day in final_days
        for a in _candidates(day, start)
        for b in _candidates(final_day, end)
        if b >= a
    ]
    if len(pairs) == 1:
        return pairs[0]
    # An exact reported elapsed duration can distinguish one DST interpretation.
    exact = [p for p in pairs if abs((p[1] - p[0]).total_seconds() - driving) < 1]
    if len(exact) == 1:
        return exact[0]
    raise ReportError("AMBIGUOUS_LOCAL_TIME")


def _parse_row(values, file_number, row_number, year):
    match = re.search(r"(\d{1,2}\.\d{2}\.\d{4})$", str(values[1]))
    if not match:
        raise ReportError("INVALID_DATE")
    try:
        day = datetime.strptime(match[1], "%d.%m.%Y").date()
    except ValueError:
        raise ReportError("INVALID_DATE") from None
    if day.year != year:
        return None
    label = _text(values[0], 300)
    if not label:
        raise ReportError("VEHICLE_LABEL_REQUIRED")
    driving = values[4]
    if isinstance(driving, time):
        driving = timedelta(hours=driving.hour, minutes=driving.minute, seconds=driving.second)
    if not isinstance(driving, timedelta) or not 0 <= driving.total_seconds() <= 604800:
        raise ReportError("INVALID_DRIVING_TIME")
    start, end = _times(day, values[2], values[3], driving.total_seconds())
    start_odometer, end_odometer = _number(values[5]), _number(values[6])
    distance = _number(values[7])
    raw_distance = str(distance) if distance is not None else None
    issues = []
    if distance is None:
        issues.append("MISSING_DISTANCE")
    elif distance < 0:
        issues.append("NEGATIVE_DISTANCE")
        distance = None
    elif distance > 3000:
        issues.append("DISTANCE_REQUIRES_REVIEW")
        distance = None
    elif distance != distance.quantize(Decimal("0.001")):
        raise ReportError("DISTANCE_PRECISION")
    return FileRow(
        file_number,
        row_number,
        label,
        start,
        end,
        distance,
        _text(values[8]),
        _text(values[9]),
        {
            "distance_km": raw_distance,
            "start_odometer_km": str(start_odometer) if start_odometer is not None else None,
            "end_odometer_km": str(end_odometer) if end_odometer is not None else None,
            "driving_seconds": int(driving.total_seconds()),
            "driver_present": bool(values[10]),
        },
        tuple(issues),
    )


def _validate_row_indices(archive, entries):
    # openpyxl expands gaps in row numbers into empty rows. Bound the indices
    # before its iterator, including sheets that turn out to be helper sheets.
    for entry in entries:
        if not (entry.filename.startswith("xl/worksheets/") and entry.filename.endswith(".xml")):
            continue
        previous = 0
        with archive.open(entry) as stream:
            for _, element in iterparse(stream, events=("end",)):
                if element.tag == "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}row":
                    raw = element.get("r", str(previous + 1))
                    if not raw.isascii() or not raw.isdigit() or len(raw) > 10:
                        raise ReportError("INVALID_WORKBOOK")
                    index = int(raw)
                    if index > MAX_ROWS + 1:
                        raise ReportError("IMPORT_LIMIT")
                    if index <= previous:
                        raise ReportError("INVALID_WORKBOOK")
                    previous = index
                element.clear()


def read_reports(contents: list[bytes], *, year: int = 2026) -> ParsedReport:
    if year != 2026:
        raise ReportError("ONLY_2026_ALLOWED")
    if not 1 <= len(contents) <= MAX_FILES or sum(map(len, contents)) > MAX_TOTAL_BYTES:
        raise ReportError("IMPORT_LIMIT")
    rows, errors, hashes = [], [], []
    outside = total = 0
    for number, content in enumerate(contents, 1):
        if not content or len(content) > MAX_FILE_BYTES:
            raise ReportError("IMPORT_LIMIT")
        hashes.append(sha256(content).hexdigest())
        try:
            with ZipFile(BytesIO(content)) as archive:
                entries = archive.infolist()
                if len(entries) > 1000 or sum(i.file_size for i in entries) > 30_000_000:
                    raise ReportError("IMPORT_LIMIT")
                if any(i.flag_bits & 1 or "vbaproject" in i.filename.lower() for i in entries):
                    raise ReportError("UNSUPPORTED_WORKBOOK")
                _validate_row_indices(archive, entries)
            workbook = load_workbook(
                BytesIO(content), read_only=True, data_only=False, keep_links=False
            )
            try:
                selected = []
                for sheet in workbook:
                    sheet.reset_dimensions()
                    header = next(sheet.iter_rows(max_row=1, max_col=12), ())
                    if tuple(c.value for c in header[:11]) == HEADERS and not header[11].value:
                        selected.append(sheet)
                if len(selected) != 1:
                    raise ReportError("HEADERS_MISMATCH")
                for row_number, cells in enumerate(selected[0].iter_rows(min_row=2, max_col=12), 2):
                    if not any(c.value is not None for c in cells):
                        continue
                    total += 1
                    if total > MAX_ROWS:
                        raise ReportError("IMPORT_LIMIT")
                    try:
                        if any(c.data_type == "f" for c in cells):
                            raise ReportError("FORMULA_NOT_ALLOWED")
                        if cells[11].value is not None:
                            raise ReportError("UNEXPECTED_COLUMN")
                        row = _parse_row([c.value for c in cells[:11]], number, row_number, year)
                        if row is None:
                            outside += 1
                        else:
                            rows.append(row)
                    except ReportError as exc:
                        errors.append({"file": number, "row": row_number, "code": str(exc)})
            finally:
                workbook.close()
        except ReportError:
            raise
        except (
            BadZipFile,
            KeyError,
            ValueError,
            TypeError,
            OSError,
            OverflowError,
            ParseError,
            DefusedXmlException,
        ):
            raise ReportError("INVALID_WORKBOOK") from None
    return ParsedReport(
        sha256("\n".join(sorted(set(hashes))).encode()).hexdigest(),
        tuple(rows),
        tuple(errors),
        outside,
        len(contents),
        total,
    )
