"""Synthetic XLSX bytes for browser tests; no files or production sources required."""

import sys
from datetime import time, timedelta
from io import BytesIO

from openpyxl import Workbook

from app.modules.trips.file_parser import HEADERS

book = Workbook()
sheet = book.active
sheet.append(list(HEADERS))
row = [
    "TEST E2E",
    "pn. 5.01.2026",
    time(9),
    time(10),
    timedelta(hours=1),
    1000,
    1012.5,
    12.5,
    "Synthetic start",
    "Synthetic end",
    "Ignored source driver",
]
sheet.append(row)
if "overlap" in sys.argv:
    row[2] = time(9, 30)
    sheet.append(row)
buffer = BytesIO()
book.save(buffer)
sys.stdout.buffer.write(buffer.getvalue())
