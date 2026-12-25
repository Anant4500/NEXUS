"""Read CSV and Excel files into plain tables.

Files from telecom companies and banks are rarely tidy: they start with a few
title lines, use other separators than a comma, or come in an old text
encoding. This module only gets the cells out. What the columns mean is
decided in ``table_columns``.
"""

from __future__ import annotations

import csv
import io
import re
import zipfile
from collections import Counter
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta

MAX_COLUMNS = 80
MAX_CELL = 500
MAX_UNPACKED = 400 * 1024 * 1024  # an .xlsx is a zip file; refuse absurd ones
MAX_BLANK_RUN = 5_000


class TableError(Exception):
    """The file cannot be read as a table (the message is shown to the user)."""


@dataclass
class Table:
    """One sheet. Rows keep the row number they have in the file."""

    rows: list[tuple[int, list[str]]]
    sheet: str | None = None        # None for a CSV file
    truncated: bool = False
    # filled in by table_columns.understand()
    header_row: int | None = None   # None when the file has no header
    columns: list[str] = field(default_factory=list)
    title: list[str] = field(default_factory=list)  # text above the header
    roles: list[str | None] = field(default_factory=list)


# --------------------------------------------------------------------- CSV

def _decode(data: bytes) -> str:
    if data[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return data.decode("utf-16", errors="replace")
    if b"\x00" in data[:4096]:
        raise TableError("This does not look like a CSV file. If it is an Excel file, "
                         "save it as .xlsx and upload that.")
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return data.decode("cp1252", errors="replace")  # older Windows programs


def _separator(text: str) -> str:
    """The separator that splits the most lines into the same number of cells."""
    sample = [line for line in text[:200_000].splitlines() if line.strip()][:60]

    def score(sep: str) -> tuple[int, int]:
        try:
            widths = Counter(len(r) for r in csv.reader(sample, delimiter=sep) if len(r) > 1)
        except csv.Error:
            return (0, 0)
        return max(((n, w) for w, n in widths.items()), default=(0, 0))

    return max(",;\t|", key=score)


def read_csv(data: bytes, max_rows: int) -> list[Table]:
    text = _decode(data)
    table = Table(rows=[])
    try:
        for number, cells in enumerate(csv.reader(io.StringIO(text, newline=""),
                                                  delimiter=_separator(text)), start=1):
            cells = [c.strip()[:MAX_CELL] for c in cells[:MAX_COLUMNS]]
            if not any(cells):
                continue
            if len(table.rows) >= max_rows:
                table.truncated = True
                break
            table.rows.append((number, cells))
    except csv.Error as exc:
        raise TableError(f"The CSV file is damaged: {exc}.") from exc
    if not table.rows:
        raise TableError("The file has no rows.")
    return [table]


# ------------------------------------------------------------------- Excel

def _cell(value) -> str:
    """Text for one Excel cell, close to what Excel shows."""
    if value is None:
        return ""
    if isinstance(value, bool):
        return "Yes" if value else "No"
    if isinstance(value, float):
        return str(int(value)) if value.is_integer() else repr(value)
    if isinstance(value, datetime):
        midnight = value.time() == time(0, 0)
        return value.strftime("%Y-%m-%d" if midnight else "%Y-%m-%d %H:%M:%S")
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, time):
        return value.strftime("%H:%M:%S")
    if isinstance(value, timedelta):
        seconds = int(value.total_seconds())
        return f"{seconds // 3600}:{seconds % 3600 // 60:02d}:{seconds % 60:02d}"
    return str(value).strip()[:MAX_CELL]


def read_xlsx(data: bytes, max_rows: int) -> list[Table]:
    from openpyxl import load_workbook

    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            if sum(i.file_size for i in z.infolist()) > MAX_UNPACKED:
                raise TableError("This Excel file is too large to open. Save the sheet you "
                                 "need as a CSV file and upload that.")
        book = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    except TableError:
        raise
    except Exception as exc:  # noqa: BLE001 - damaged or password-protected
        raise TableError("The Excel file could not be opened. It may be damaged or "
                         "protected with a password.") from exc

    tables: list[Table] = []
    left = max_rows
    try:
        for sheet in book.worksheets:
            table = Table(rows=[], sheet=sheet.title)
            blank = 0
            for number, cells in enumerate(
                    sheet.iter_rows(max_col=MAX_COLUMNS, values_only=True), start=1):
                texts = [_cell(c) for c in cells]
                while texts and not texts[-1]:
                    texts.pop()
                if not texts:
                    blank += 1
                    if blank > MAX_BLANK_RUN:
                        break
                    continue
                blank = 0
                if left <= 0:
                    table.truncated = True
                    break
                left -= 1
                table.rows.append((number, texts))
            if table.rows:
                tables.append(table)
    except Exception as exc:  # noqa: BLE001 - a sheet that breaks half way
        raise TableError("The Excel file is damaged and could not be read to the end.") from exc
    finally:
        book.close()
    if not tables:
        raise TableError("The Excel file has no rows.")
    return tables


# ------------------------------------------------------------ dates & amounts

_MONTHS = {m: i for i, m in enumerate(
    ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"), 1)}
_YMD = re.compile(r"(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})(?!\d)")
_COMPACT = re.compile(r"(20\d{2})(\d{2})(\d{2})(?!\d)")
_DMY = re.compile(r"(\d{1,2})[-/. ](\d{1,2})[-/. ](\d{4}|\d{2})(?!\d)")
_DMONY = re.compile(r"(\d{1,2})[-/. ]?([A-Za-z]{3,9})[-/., ]*(\d{4}|\d{2})(?!\d)")
_TIME = re.compile(r"(?<!\d)(\d{1,2})[:.](\d{2})(?:[:.](\d{2}))?(?:\.\d+)?\s*([AaPp]\.?[Mm])?")


def month_first(values) -> bool:
    """Whether a column writes 06/25/2026. Dates are day-first (India) unless
    the column itself proves otherwise."""
    pairs = [(int(m.group(1)), int(m.group(2))) for m in
             (_DMY.match(str(v).strip()) for v in values) if m]
    return any(b > 12 for _, b in pairs) and not any(a > 12 for a, _ in pairs)


def _make_date(y: int, m: int, d: int) -> date | None:
    try:
        return date(y + 2000 if y < 100 else y, m, d)
    except ValueError:
        return None


def _split_date(text: str, us: bool) -> tuple[date | None, str]:
    """(the date at the start of the text, what follows it)."""
    for rx, build in (
        (_YMD, lambda g: _make_date(int(g[0]), int(g[1]), int(g[2]))),
        (_COMPACT, lambda g: _make_date(int(g[0]), int(g[1]), int(g[2]))),
        (_DMY, lambda g: _make_date(int(g[2]), *((int(g[0]), int(g[1])) if us else (int(g[1]), int(g[0]))))),
        (_DMONY, lambda g: _make_date(int(g[2]), _MONTHS.get(g[1][:3].lower(), 0), int(g[0]))),
    ):
        m = rx.match(text)
        if m and (found := build(m.groups())):
            return found, text[m.end():]
    return None, text


def _find_time(text: str) -> time | None:
    m = _TIME.search(text)
    if not m:
        compact = re.fullmatch(r"\s*(\d{2})(\d{2})(\d{2})\s*", text)  # 184005
        if not compact:
            return None
        h, mi, s, half = int(compact[1]), int(compact[2]), int(compact[3]), None
    else:
        h, mi, s, half = int(m[1]), int(m[2]), int(m[3] or 0), (m[4] or "")[:1].lower()
    if half == "p" and h < 12:
        h += 12
    elif half == "a" and h == 12:
        h = 0
    try:
        return time(h, mi, s)
    except ValueError:
        return None


def parse_when(date_text: str, time_text: str = "", us: bool = False) -> tuple[datetime | None, bool]:
    """(moment, has a time of day). Either cell may hold the full date and time."""
    date_text, time_text = (date_text or "").strip(), (time_text or "").strip()
    day, rest = _split_date(date_text, us)
    if day is None:
        day, time_text = _split_date(time_text, us)
        rest = ""
    if day is None:
        return None, False
    clock = _find_time(rest) or _find_time(time_text)
    return datetime.combine(day, clock or time(0, 0)), clock is not None


def parse_seconds(text: str, minutes: bool = False) -> int:
    """A duration: ``124``, ``02:04``, ``00:02:04``, ``2 min 4 sec``."""
    text = (text or "").strip().lower()
    if re.fullmatch(r"\d+:\d{1,2}(:\d{1,2})?", text):
        parts = [int(p) for p in text.split(":")]
        return parts[0] * 60 + parts[1] if len(parts) == 2 else parts[0] * 3600 + parts[1] * 60 + parts[2]
    units = {"h": 3600, "m": 60, "s": 1}
    worded = re.findall(r"(\d+)\s*(h|m|s)", text)
    if worded:
        return sum(int(n) * units[u] for n, u in worded)
    m = re.fullmatch(r"(\d+)(\.\d+)?", text)
    if not m:
        return 0
    return round(float(text) * 60) if minutes else round(float(text))


def parse_amount(text: str) -> float | None:
    """``Rs. 1,20,000.50 Dr`` -> 120000.5"""
    m = re.search(r"\d[\d,]*(?:\.\d+)?|\.\d+", text or "")
    if not m:
        return None
    return float(m.group(0).replace(",", ""))
