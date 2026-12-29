"""Turn the rows of a call list, phone list, bank or tower file into items to
review.

Rows are grouped: 231 calls from one phone to another become one link that
knows how many calls there were, when, and in which rows of the file. Nothing
is guessed. A link exists only when the columns state it, and rows that could
not be used are counted and reported.
"""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime

from . import identifiers
from .table_columns import kind_of, needs_choice, not_understood, understand
from .tables import Table, month_first, parse_amount, parse_seconds, parse_when

MAX_ROW_REFS = 5_000   # row numbers, times and payments kept per item
EPOCH = datetime(2000, 1, 1)  # times are kept as minutes since then, as written in the file
SHEET = 10_000_000     # row 12 of the third sheet is kept as 20000012

_ORG = re.compile(r"(?i)\b(?:pvt\.?|ltd\.?|limited|llp|llc|inc\.?|corporation|company|firm|traders|trading|exim|"
                  r"industries|enterprises?|group|agency|agencies|bureau|bank|associates|services|solutions|"
                  r"store|stores|mart|& sons|and sons|& co|"
                  r"stationers|suppliers|distributors|dealers|developers|builders|constructions?|contractors|consul"
                  r"tants|textiles|garments|electronics|electricals|hardware|medicals?|pharma|foods?|hotels?|restaurant|exports?|imports?|motors|tours|jewellers|finance|logistics|transport|studio|clinic|mills?)\b")
_CASE_REF = re.compile(r"CASE-\d{4}-\d{3,}")
_WORDS = re.compile(r"[a-z]+")
_IN = {"in", "incoming", "mt", "mtc", "smt", "received", "terminating", "inbound", "term"}
_SMS = {"sms", "smt", "smo", "message", "messages", "msg", "text"}


def is_organization(name: str) -> bool:
    return bool(_ORG.search(name))


# ------------------------------------------------------------------ grouping

@dataclass
class Item:
    """An entity found in the file, with the rows it was found in."""
    type: str
    name: str
    column: str
    method: str
    confidence: float
    rows: list[int] = field(default_factory=list)
    count: int = 0
    snippet: str = ""
    latitude: float | None = None
    longitude: float | None = None
    own_record: bool = False         # the file is the call record of this very phone
    cash_in: list = field(default_factory=list)  # accounts: [date, amount] paid in as cash
    unnamed_in: list = field(default_factory=list)   # [date, amount] from or to nobody the statement names
    unnamed_out: list = field(default_factory=list)

    def add(self, row: int) -> None:
        if not self.rows or self.rows[-1] != row:
            self.count += 1
            if len(self.rows) < MAX_ROW_REFS:
                self.rows.append(row)


@dataclass
class Link:
    """A connection stated by the file, over all rows that state it."""
    source: tuple[str, str]
    type: str
    target: tuple[str, str]
    column: str
    method: str
    confidence: float
    rows: list[int] = field(default_factory=list)
    count: int = 0
    messages: int = 0
    seconds: int = 0
    amount: float = 0.0
    days: dict = field(default_factory=dict)
    timed: bool = True
    snippet: str = ""
    times: list[int] = field(default_factory=list)
    payments: list = field(default_factory=list)  # [date, amount, cash or None when not stated]

    def add(self, row: int, when: datetime | None = None, timed: bool = False, seconds: int = 0,
            message: bool = False, amount: float | None = None, cash: bool | None = None) -> None:
        self.count += 1
        self.messages += message
        self.seconds += seconds
        self.amount += amount or 0.0
        if len(self.rows) < MAX_ROW_REFS:
            self.rows.append(row)
        if when is None:
            return
        self.timed = self.timed and timed
        if timed and len(self.times) < MAX_ROW_REFS:
            self.times.append(int((when - EPOCH).total_seconds() // 60))
        if amount and len(self.payments) < MAX_ROW_REFS:
            self.payments.append([when.date().isoformat(), amount, cash])
        day = self.days.setdefault(when.date().isoformat(), {
            "first": when, "last": when, "count": 0, "messages": 0, "seconds": 0, "amount": 0.0,
            "timed": timed})
        day["first"], day["last"] = min(day["first"], when), max(day["last"], when)
        day["count"] += 1
        day["messages"] += message
        day["seconds"] += seconds
        day["amount"] += amount or 0.0
        day["timed"] = day["timed"] and timed


# ------------------------------------------------------------------- wording

def format_amount(value: float) -> str:
    """Indian digit grouping: 1250000 -> 12,50,000"""
    whole, cents = f"{value:.2f}".split(".")
    if len(whole) > 3:
        whole = re.sub(r"(?<=\d)(?=(\d\d)+$)", ",", whole[:-3]) + "," + whole[-3:]
    return whole if cents == "00" else f"{whole}.{cents}"


def format_seconds(seconds: int) -> str:
    h, m, s = seconds // 3600, seconds % 3600 // 60, seconds % 60
    if h:
        return f"{h} h {m} min"
    return (f"{m} min {s} s" if s else f"{m} min") if m else f"{s} s"


def _many(n: int, one: str) -> str:
    return f"{n:,} {one}{'' if n == 1 else 's'}"


def _date(d: datetime, timed: bool = True) -> str:
    return f"{d.day} {d:%b %Y}" + (f", {d:%H:%M}" if timed else "")


def summarize(details: dict) -> str:
    """One line for a grouped link: "231 calls · 10 Mar 2026, 09:05 to ..."."""
    what = details["kind"]
    parts = []
    if what == "calls":
        calls = details["count"] - details["messages"]
        parts.append(" and ".join(_many(n, w) for n, w in ((calls, "call"), (details["messages"], "message")) if n))
    elif what == "transfers":
        parts.append(_many(details["count"], "transfer"))
        if details["amount"]:
            parts.append(f"{format_amount(details['amount'])} in total")
    elif what == "sightings":
        parts.append(_many(details["count"], "record"))
    if details.get("first"):
        first, last = (datetime.fromisoformat(details[k]) for k in ("first", "last"))
        timed = details["timed"]
        parts.append(_date(first, timed) if first == last else f"{_date(first, timed)} to {_date(last, timed)}")
    if details.get("seconds"):
        parts.append(f"{format_seconds(details['seconds'])} talked")
    return " · ".join(parts)


_KIND_OF_LINK = {"CALLED": "calls", "MESSAGED": "calls", "TRANSFERRED_TO": "transfers", "LOCATED_AT": "sightings"}


# -------------------------------------------------------------------- reading

def account_in_title(table: Table) -> str | None:
    """The number in "Statement of Account No 5010..." above the table."""
    found = {m for line in table.title for m in identifiers.RE_ACCOUNT_NAMED.findall(line)}
    return next(iter(found)) if len(found) == 1 else None


def phone_in_title(table: Table) -> str | None:
    """The number in "Call details of Mobile No 98..." above the table."""
    found = {p for line in table.title for m in identifiers.RE_PHONE.finditer(line)
             if (p := identifiers.phone(m.group(0)))}
    return next(iter(found)) if len(found) == 1 else None


def _not_data(cells: list[str], columns: list[str]) -> bool:
    """Footer lines ("system generated report") and repeated headers."""
    filled = [c for c in cells if c]
    if len(columns) >= 3 and len(filled) == 1 and identifiers.phone(filled[0]) is None:
        return True
    return len(filled) > 1 and all(a == b for a, b in zip(cells, columns) if a)


class _Reader:
    """Collects the items of all sheets of one file."""

    def __init__(self) -> None:
        self.items: dict[tuple[str, str], Item] = {}
        self.links: dict[tuple, Link] = {}
        self.offset = 0  # sheet number * SHEET

    # -- collecting ---------------------------------------------------------
    def item(self, etype: str, name: str, row: int, column: str, snippet: str,
             method: str, confidence: float) -> tuple[str, str]:
        key = (etype, re.sub(r"\s+", " ", name).strip().casefold())
        found = self.items.get(key)
        if found is None:
            found = self.items[key] = Item(etype, re.sub(r"\s+", " ", name).strip(), column, method,
                                           confidence, snippet=snippet)
        found.add(self.offset + row)
        return key

    def link(self, source, ltype: str, target, row: int, column: str, snippet: str, method: str,
             confidence: float, **facts) -> None:
        if source is None or target is None or source == target:
            return
        key = (source, ltype, target)
        found = self.links.get(key)
        if found is None:
            found = self.links[key] = Link(source, ltype, target, column, method, confidence, snippet=snippet)
        found.add(self.offset + row, **facts)

    # -- one sheet ----------------------------------------------------------
    def read(self, table: Table, kind: str | None) -> list[str]:
        at: dict[str, int] = {}
        several: dict[str, list[int]] = {}
        for i, role in enumerate(table.roles):
            if role and role != "ignore":
                at.setdefault(role, i)
                several.setdefault(role, []).append(i)
        columns = table.columns
        us_dates = month_first(c[at["date"]] for _, c in table.rows[:5000] if "date" in at and at["date"] < len(c))
        minutes = "duration" in at and "min" in columns[at["duration"]].lower()
        title_phone = phone_in_title(table)
        subject = self._subject(table, at, title_phone) if kind == "calls" else None
        problems: Counter = Counter()
        examples: dict[str, str] = {}

        def problem(what: str, value: str) -> None:
            problems[what] += 1
            examples.setdefault(what, value)

        for row, cells in table.rows:
            if _not_data(cells, columns):
                continue

            def cell(role: str) -> str:
                i = at.get(role)
                value = cells[i] if i is not None and i < len(cells) else ""
                return "" if identifiers.is_empty(value) else value

            snippet = " · ".join(f"{columns[i]}: {c}" for i, c in enumerate(cells)
                                 if c and i < len(columns) and table.roles[i] not in (None, "ignore"))[:240]

            def phone(role: str, i: int | None = None):
                """The phone in a cell as an item key, or None."""
                i = at.get(role) if i is None else i
                value = cells[i] if i is not None and i < len(cells) else ""
                if identifiers.is_empty(value):
                    return None
                number = identifiers.phone(value)
                if number is None:
                    if identifiers.is_shortened(value):
                        problem("shortened", value)
                    elif identifiers.is_service_number(value):
                        problem("service", value)
                    else:
                        problem("unreadable", value)
                    return None
                return self.item("phone", number, row, columns[i], snippet, "pattern:phone", 0.95)

            def named(role: str):
                value = cell(role)
                if not re.search(r"[^\W\d_]", value):
                    return None
                return self.item("organization" if is_organization(value) else "person", value, row,
                                 columns[at[role]], snippet, f"structured:{role}_column", 0.90)

            def account(role: str, i: int | None = None):
                i = at.get(role) if i is None else i
                value = cells[i] if i is not None and i < len(cells) else ""
                if identifiers.is_empty(value):
                    return None
                number = identifiers.account(value)
                if number is None:
                    problem("shortened" if identifiers.is_shortened(value) else "account", value)
                    return None
                return self.item("account", number, row, columns[i], snippet, "pattern:account", 0.90)

            when, timed = parse_when(cell("date"), cell("time"), us_dates)
            if when is None and (cell("date") or cell("time")):
                problem("date", cell("date") or cell("time"))
            place = self._place(table, at, cell, row, snippet)
            facts = {"when": when, "timed": timed}

            if kind == "calls":
                self._call(at, row, cell, phone, named, place, snippet, subject, title_phone, minutes, several,
                           cells, facts)
                people = [named("person")]
                phones = [phone("phone", i) for i in several.get("phone", [])]
            elif kind == "transfers":
                self._transfer(at, row, cell, account, named, snippet, facts, self._cash(several, cells, columns))
                people = [named("person")]
                phones = [phone("phone", i) for i in several.get("phone", [])]
            elif kind == "statement":
                self._statement(table, at, row, cell, account, snippet, facts, several, cells, problem)
                people, phones = [named("person")], []
                self.link(people[0], "OWNS", account("account"), row, "", snippet,
                          "rule:column_pair_person_account", 0.85)
            else:
                people = [named(r) for r in ("person", "from_name", "to_name") if r in at]
                phones = self._phones(several, cells, phone)
                accounts = [account(r, i) for r in ("account", "from_account", "to_account")
                            for i in several.get(r, [])]
                who = next((p for p in people if p), None)
                for number in phones:
                    self.link(who, "OWNS", number, row, "", snippet, "rule:column_pair_person_phone", 0.90)
                for number in accounts:
                    self.link(who, "OWNS", number, row, "", snippet, "rule:column_pair_person_account", 0.85)
                if kind == "towers" or who is None:  # a tower record is about the phone
                    for number in phones:
                        self.link(number, "LOCATED_AT", place, row, "", snippet, "rule:phone_at_tower", 0.85,
                                  **facts)
                else:  # an address belongs to the person
                    self.link(who, "LOCATED_AT", place, row, "", snippet, "rule:column_pair_person_location",
                              0.80, **facts)

            who = next((p for p in people if p), None)
            if who is None:
                who = next((named(r) for r in ("from_name", "to_name") if r in at and cell(r)), None)
            for i in several.get("vehicle", []):
                value = cells[i] if i < len(cells) else ""
                if not identifiers.is_empty(value):
                    car = self.item("vehicle", identifiers.canonical("vehicle", value), row, columns[i], snippet,
                                    "pattern:vehicle", 0.95)
                    self.link(who, "OWNS", car, row, "", snippet, "rule:column_pair_person_vehicle", 0.90)
                    self.link(car, "LOCATED_AT", place if who is None else None, row, "", snippet,
                              "rule:vehicle_at_place", 0.80, **facts)
            if cell("organization"):
                org = self.item("organization", cell("organization"), row, columns[at["organization"]], snippet,
                                "structured:organization_column", 0.90)
                self.link(who, "ASSOCIATED_WITH", org, row, "", snippet, "rule:column_pair_person_org", 0.70)
            if _CASE_REF.fullmatch(cell("case_reference")):
                ref = self.item("case", cell("case_reference"), row, columns[at["case_reference"]], snippet,
                                "pattern:case_reference", 0.98)
                self.link(who, "INVOLVED_IN", ref, row, "", snippet, "rule:column_pair_person_case", 0.80)

        return _notes(table, problems, examples)

    # -- parts of a row -------------------------------------------------------
    @staticmethod
    def _phones(several, cells, phone) -> list:
        """All phones of a row; one cell may hold several ("98.., 97..")."""
        found = []
        for role in ("phone", "target", "caller", "callee", "other"):
            for i in several.get(role, []):
                whole = cells[i] if i < len(cells) else ""
                parts = [p for p in re.split(r"[,;/|\n]+", whole) if p.strip()]
                if len(parts) > 1 and any(identifiers.phone(p) for p in parts):
                    for part in parts:
                        cells[i] = part
                        found.append(phone(role, i))
                    cells[i] = whole
                else:
                    found.append(phone(role, i))
        return found

    @staticmethod
    def _subject(table: Table, at: dict[str, int], title_phone: str | None) -> str | None:
        """The phone whose own record this is. Its towers are in the file, not
        those of the phones it talked to."""
        if "target" in at:
            return "target"
        if title_phone:
            return title_phone
        a, b = at.get("caller"), at.get("callee")
        seen: Counter = Counter()
        rows = 0
        for _, cells in table.rows:
            pair = {identifiers.phone(cells[i]) for i in (a, b) if i is not None and i < len(cells)} - {None}
            rows += bool(pair)
            seen.update(pair)
        always = [n for n, count in seen.items() if count >= 0.95 * rows]
        return always[0] if len(always) == 1 else "caller"

    def _place(self, table: Table, at, cell, row: int, snippet: str):
        name, tower = cell("location"), cell("cell_id")
        lat, lon = _coordinates(cell("latitude"), cell("longitude"), cell("lat_long"))
        if name:
            role, method, confidence = "location", "structured:location_column", 0.80
        elif tower:
            role, method, confidence, name = "cell_id", "structured:tower_id", 0.80, f"Tower {tower}"
        else:
            return None
        key = self.item("location", name, row, table.columns[at[role]], snippet, method, confidence)
        item = self.items[key]
        if item.latitude is None and lat is not None:
            item.latitude, item.longitude = lat, lon
        return key

    def _call(self, at, row, cell, phone, named, place, snippet, subject, title_phone, minutes, several,
              cells, facts) -> None:
        words = {w for i in several.get("call_type", []) if i < len(cells) for w in _WORDS.findall(cells[i].lower())}
        message = bool(words & _SMS)
        if "caller" in at or "target" in at:
            a = phone("caller" if "caller" in at else "target")
        else:
            a = self.item("phone", title_phone, row, "title", snippet, "pattern:phone", 0.95)
        b = phone("callee" if "callee" in at else "other")
        if subject == "target":
            owner = phone("target")
        elif subject == "caller" or (a and a[1] == subject):
            owner = a
        else:
            owner = b if b and b[1] == subject else None
        a_name, b_name = named("from_name"), named("to_name")
        self.link(a_name, "OWNS", a, row, "", snippet, "rule:column_pair_person_phone", 0.90)
        self.link(b_name, "OWNS", b, row, "", snippet, "rule:column_pair_person_phone", 0.90)
        # An A-party record lists incoming calls too; those were made by B.
        # "Calling"/"Called" columns already say who called.
        if "caller" not in at and words & _IN:
            a, b = b, a
        if a and b:
            self.link(a, "CALLED", b, row, "", snippet, "rule:column_pair_cdr", 0.90, message=message,
                      seconds=0 if message else parse_seconds(cell("duration"), minutes), **facts)
        if owner and subject != "caller":
            self.items[owner].own_record = True
        self.link(owner, "LOCATED_AT", place, row, "", snippet, "rule:phone_at_tower",
                  0.85 if subject != "caller" else 0.75, **facts)

    @staticmethod
    def _cash(several, cells, columns) -> bool | None:
        """Whether the row says that it was cash; None when the file has no
        column that would say so."""
        texts = [cells[i].lower() for i in several.get("payment_mode", []) if i < len(cells)]
        if any(re.search(r"\bcash\b|\bcdm\b", t) for t in texts):
            return True
        modes = any(re.search(r"mode|channel|instrument", columns[i].lower()) for i in several.get("payment_mode", []))
        return False if modes and any(texts) else None

    def _statement(self, table, at, row, cell, account, snippet, facts, several, cells, problem) -> None:
        """A bank statement: one account, money in and out. The other side is
        known only when the description holds a UPI id or an account number."""
        own = account("account") if "account" in at else self.item(
            "account", account_in_title(table), row, "title", snippet, "pattern:account", 0.95)
        paid, received = parse_amount(cell("debit")), parse_amount(cell("credit"))
        amount = parse_amount(cell("amount")) or paid or received
        came_in = bool(received and not paid) or cell("debit_credit").strip().lower().startswith(("c", "deposit"))
        cash = self._cash(several, cells, table.columns)
        if own and came_in and cash and amount and facts["when"] and len(self.items[own].cash_in) < MAX_ROW_REFS:
            self.items[own].cash_in.append([facts["when"].date().isoformat(), amount])
        text = " ".join(cells[i] for i in several.get("payment_mode", []) if i < len(cells))
        other = re.search(r"[\w.+-]{2,}@[A-Za-z][A-Za-z.]*", text)
        if own and not other and amount and facts["when"] and not (came_in and cash):
            kept = self.items[own].unnamed_in if came_in else self.items[own].unnamed_out
            if len(kept) < MAX_ROW_REFS:
                kept.append([facts["when"].date().isoformat(), amount])
            problem("unnamed", text[:60] or f"{amount:.0f}")
        if own and other:
            them = self.item("account", other.group(0).lower(), row, "description", snippet, "pattern:upi_id", 0.85)
            a, b = (them, own) if came_in else (own, them)
            self.link(a, "TRANSFERRED_TO", b, row, "", snippet, "rule:statement_upi", 0.85, amount=amount, cash=False, **facts)

    def _transfer(self, at, row, cell, account, named, snippet, facts, cash) -> None:
        if "from_account" in at:
            a, b = account("from_account"), account("to_account")
        else:
            a, b = account("account"), account("to_account")
        self.link(named("from_name"), "OWNS", a, row, "", snippet, "rule:column_pair_person_account", 0.85)
        self.link(named("to_name"), "OWNS", b, row, "", snippet, "rule:column_pair_person_account", 0.85)
        paid, received = parse_amount(cell("debit")), parse_amount(cell("credit"))
        amount = parse_amount(cell("amount")) or paid or received
        if "from_account" not in at:  # a statement: money can go either way
            sign = cell("debit_credit").strip().lower()
            if (received and not paid) or sign.startswith(("c", "deposit")):
                a, b = b, a
        self.link(a, "TRANSFERRED_TO", b, row, "", snippet, "rule:column_pair_transfer", 0.90, amount=amount, cash=cash,
                  **facts)


def _coordinates(lat: str, lon: str, both: str) -> tuple[float | None, float | None]:
    if both:
        lat, lon = (re.findall(r"-?\d+\.\d+", both) + ["", ""])[:2]
    try:
        y, x = float(lat), float(lon)
    except ValueError:
        return None, None
    return (y, x) if -90 <= y <= 90 and -180 <= x <= 180 and (y, x) != (0.0, 0.0) else (None, None)


def _notes(table: Table, problems: Counter, examples: dict[str, str]) -> list[str]:
    """What the investigator has to know about rows that were not used."""
    def rows(n: int) -> str:
        return "1 row has" if n == 1 else f"{n:,} rows have"

    notes = []
    if table.truncated:
        notes.append(f"Only the first {len(table.rows):,} rows were read. Split the file and upload the rest separately.")
    for what, text in (
        ("shortened", "a number that Excel has shortened, such as {x}, so its last digits are lost. In Excel, format "
                      "that column as Number without decimals, save, and upload the file again"),
        ("service", "a service or company number, such as {x}. These were left out"),
        ("unreadable", "a phone number that could not be read, such as “{x}”"),
        ("account", "an account number that could not be read, such as “{x}”"),
        ("date", "a date that could not be read, such as “{x}”"),
        ("unnamed", "no account on the other side, such as “{x}”. The amounts count in the totals of this account, "
                    "but are linked to nobody"),
    ):
        if problems[what]:
            notes.append(f"{rows(problems[what])} {text.format(x=examples[what])}.")
    return notes


# ------------------------------------------------------------------- results

def _details(link: Link) -> dict:
    kind = _KIND_OF_LINK.get(link.type)
    if kind is None or (kind == "sightings" and not link.days):
        return {"rows": link.rows, "count": link.count}
    days = [link.days[d] for d in sorted(link.days)]
    return {
        "kind": kind, "count": link.count, "messages": link.messages, "seconds": link.seconds,
        "amount": round(link.amount, 2), "timed": link.timed, "rows": link.rows,
        "first": days[0]["first"].isoformat() if days else None,
        "last": max(d["last"] for d in days).isoformat() if days else None,
        **({"times": link.times} if link.times else {}), **({"payments": link.payments} if link.payments else {}),
        "days": [{**d, "first": d["first"].isoformat(), "last": d["last"].isoformat(),
                  "amount": round(d["amount"], 2)} for d in days],
    }


def extract(tables: list[Table], chosen: dict | None, document_id: int):
    """(entities, relationships, a description of each sheet for the screen)."""
    from .entity_extraction import ExtractedEntity, ExtractedRelationship, SourceRef

    reader = _Reader()
    sheets = []
    for index, table in enumerate(tables):
        understand(table, (chosen or {}).get(str(index)))
        kind = kind_of(table.roles, phone_in_title(table), account_in_title(table))
        reader.offset = index * SHEET
        notes = reader.read(table, kind) if kind else []
        if kind and (unknown := not_understood(table)):
            notes.append(f"{'This column was' if len(unknown) == 1 else 'These columns were'} not understood and left out: "
                         f"{', '.join(unknown[:12])}{' and others' if len(unknown) > 12 else ''}. If something is missing, "
                         "choose the meaning of the columns below.")
        sheets.append({
            "sheet": table.sheet, "kind": kind, "rows": len(table.rows), "header_row": table.header_row,
            "columns": table.columns, "roles": table.roles, "notes": notes,
            "needs_choice": str(index) not in (chosen or {}) and needs_choice(table, kind),
        })

    def source(rows: list[int], snippet: str, **more) -> SourceRef:
        return SourceRef(document_id=document_id, row=rows[0] % SHEET, sheet=tables[rows[0] // SHEET].sheet,
                         snippet=snippet, **more)

    entities = [ExtractedEntity(
        type=i.type, name=i.name, confidence=i.confidence, method=i.method,
        source=source(i.rows, i.snippet, column=i.column, value=i.name),
        details={"count": i.count, "rows": i.rows,
                 **({"latitude": i.latitude, "longitude": i.longitude} if i.latitude is not None else {}),
                 **({"own_record": True} if i.own_record else {}), **{k: v for k in ("cash_in", "unnamed_in", "unnamed_out") if (v := getattr(i, k))}},
    ) for i in reader.items.values()]

    relationships = []
    for link in reader.links.values():
        details = _details(link)
        relationships.append(ExtractedRelationship(
            source_type=link.source[0], source_name=reader.items[link.source].name,
            target_type=link.target[0], target_name=reader.items[link.target].name,
            relationship_type="MESSAGED" if link.type == "CALLED" and link.messages == link.count else link.type,
            confidence=link.confidence, method=link.method,
            supporting=source(link.rows, summarize(details) if "kind" in details else link.snippet),
            details=details))
    return entities, relationships, sheets


def describe_rows(rows: list[int], sheets: list[str | None]) -> str:
    """"rows 4-7 and 9" - where in the file the item was found."""
    parts, more = [], 0
    for index in sorted({r // SHEET for r in rows}):
        numbers = sorted(r % SHEET for r in rows if r // SHEET == index)
        runs: list[list[int]] = []
        for n in numbers:
            if runs and n == runs[-1][1] + 1:
                runs[-1][1] = n
            else:
                runs.append([n, n])
        more += sum(b - a + 1 for a, b in runs[6:])
        text = ", ".join(str(a) if a == b else f"{a}-{b}" for a, b in runs[:6])
        name = f" of sheet {sheets[index]}" if index < len(sheets) and sheets[index] else ""
        parts.append(f"row{'s' if len(numbers) > 1 else ''} {text}{name}")
    return "; ".join(parts) + (f" and {more:,} more" if more else "")


def describe_day(details: dict, day: dict, source: str, target: str) -> str:
    """What the timeline says about one day of a grouped link."""
    text = _day_text(details, day, source, target)
    return text if day["timed"] else f"{text} (time not recorded)"


def _day_text(details: dict, day: dict, source: str, target: str) -> str:
    first, last = (datetime.fromisoformat(day[k]) for k in ("first", "last"))
    span = f" between {first:%H:%M} and {last:%H:%M}" if day["timed"] and first != last else ""
    if details["kind"] == "transfers":
        amount = format_amount(day["amount"]) if day["amount"] else ""
        if day["count"] == 1:
            return f"{amount or 'Money'} sent from {source} to {target}"
        return f"{day['count']} transfers from {source} to {target}{span}" + (f", {amount} in total" if amount else "")
    if details["kind"] == "sightings":
        return f"{source} was at {target}" + (f" ({day['count']} records{span})" if day["count"] > 1 else "")
    calls = day["count"] - day["messages"]
    talked = f" ({format_seconds(day['seconds'])}{' in total' if calls > 1 else ''})" if day["seconds"] else ""
    texts = _many(day["messages"], "message")
    if not calls:
        return f"{source} sent {texts} to {target}{span}"
    times = "" if calls == 1 else f" {calls} times"
    if day["messages"]:
        return f"{source} called {target}{times or ' once'} and sent {texts}{span}{talked}"
    return f"{source} called {target}{times}{span}{talked}"
