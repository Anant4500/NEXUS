"""Work out what the columns of a table mean.

Headers differ between telecom companies, banks and police stations, so each
column is matched against the wordings they use. When the header does not
help, the values do: a column full of mobile numbers is a phone column. What
is still unclear is left open, and the investigator chooses it on screen.
"""

from __future__ import annotations

import re

from . import identifiers
from .tables import Table, _split_date

# role -> what the investigator sees. The order is the order on screen.
ROLES: dict[str, str] = {
    "ignore": "Not needed",
    "caller": "Phone that called",
    "callee": "Phone that was called",
    "target": "Phone this record is about (A party)",
    "other": "Other phone (B party)",
    "call_type": "Incoming, outgoing or SMS",
    "duration": "Duration",
    "phone": "Phone number",
    "person": "Person's name",
    "from_name": "Name of the caller or sender",
    "to_name": "Name of the person called or receiver",
    "account": "Bank account",
    "from_account": "Account the money came from",
    "to_account": "Account the money went to",
    "amount": "Amount",
    "debit": "Amount paid out",
    "credit": "Amount received",
    "debit_credit": "Debit or credit",
    "payment_mode": "How it was paid, or description",
    "date": "Date, or date and time",
    "time": "Time",
    "location": "Place or tower name",
    "cell_id": "Tower ID",
    "latitude": "Latitude",
    "longitude": "Longitude",
    "lat_long": "Latitude and longitude together",
    "vehicle": "Vehicle number",
    "organization": "Company or organisation",
    "case_reference": "Case number",
}
# Roles that several columns may have at the same time.
REPEATABLE = {"ignore", "phone", "call_type", "vehicle", "account", "payment_mode"}
# At least one of these is needed to find anything in the file.
FINDS_SOMETHING = {"caller", "callee", "target", "other", "phone", "person", "from_name", "to_name",
                   "account", "from_account", "to_account", "location", "cell_id", "vehicle",
                   "organization", "case_reference"}

_NO = r"(?: (?:no|nos|num|number|numbers|id))?"
_PHONE_WORDS = r"(?:(?: tele)?(?: ?phone)|(?: mobile)|(?: msisdn))?"
_ACC = r"(?:a c|ac|acc|acct|account)"
_HOLDER = r"(?: (?:account|acct|acc|a c))?(?: holder)?"

# First match wins. Headers arrive lower-case with single spaces ("a_party-no" -> "a party no").
_RULES: list[tuple[str, str]] = [
    ("ignore", r"\b(imei|imsi|lrn|smsc|sms cent(er|re)|msc|roam\w*|forward\w*|fow|tg|ip|port|balance|"
               r"email|gender|sex|age|dob|pin ?code|ifsc|micr|cheque|utr|rrn|connection|sr|serial)\b"),
    ("ignore", r"\b(father|mother|husband|wife|spouse|guardian|bank|branch|file|user|circle|operator|"
               r"provider|state|district|sheet)s? .*\bname\b|^(bank|branch|operator|provider|circle)$"),
    ("ignore", r"\b(last|end|termination|disconnect\w*)\b.*\b(cell|cgi|bts|site|tower|time|date|lat\w*|long\w*)\b"
               r"|\bvalue date\b|\bdate of birth\b"),
    ("lat_long", r"\blat\w*\b.*\b(long?|lng|longitude)\b"),
    ("latitude", r"\b(lat|latitude)\b"),
    ("longitude", r"\b(long?|lng|longitude)\b"),
    # names of the two sides
    ("from_name", rf"^(caller|calling|calling party|a party|from|sender|remitter|payer|debtor){_HOLDER} name$"
                  r"|^name of (the )?(caller|sender|remitter|payer)$"),
    ("to_name", rf"^(callee|called|called party|b party|to|receiver|beneficiary|payee|creditor|counter ?party)"
                rf"{_HOLDER} name$|^name of (the )?(callee|receiver|beneficiary|payee)$|^(beneficiary|payee)$"),
    ("from_name", rf"^(from|sender|remitter|payer|debit) (?:{_ACC} )?holder$"),
    ("to_name", rf"^(to|receiver|beneficiary|payee|credit) (?:{_ACC} )?holder$"),
    # "Account Holder", "Mobile Owner", "Registered To": a person, not a number
    ("person", rf"^(?:(?:bank )?{_ACC}|card|sim|phone|mobile|vehicle|car|registered|present|current|first|joint)"
               r"(?: (?:no|number))? (?:holder|owner|subscriber)s?(?: details)?$|"
               r"^(?:held|owned|used|registered) by$|^(?:registered|issued|belongs) (?:to|in(?: the)? name of)$|^in(?: the)? name of$"),
    # the two accounts
    ("from_account", rf"^(from|source|remitter|remitting|sender|debit|debited|payer|origin\w*)( bank)? {_ACC}{_NO}$"),
    ("to_account", rf"^(to|dest\w*|beneficiary|receiver|receiving|credit|credited|payee|counter ?party|opposite|"
                   rf"other)( party)?( bank)? {_ACC}{_NO}$"),
    ("account", rf"^(bank )?{_ACC}{_NO}$|^(upi|vpa)( id)?$"),
    # the two phones
    ("target", rf"^(target|search|a ?party|party a|a)( a party)?( value)?{_PHONE_WORDS}{_NO}$|\ba party\b.*\b(no|number)\b"),
    ("other", rf"^(other|opposite|b ?party|party b|b|connected|contacted)( party)?{_PHONE_WORDS}{_NO}$|"
              r"\bb party\b.*\b(no|number)\b"),
    ("caller", rf"^(caller|calling|call from|originat\w+|from|source)( party)?{_PHONE_WORDS}{_NO}$"),
    ("callee", rf"^(callee|called|call to|diall?ed|terminating|to|destination|receiver|receiving)( party)?"
               rf"{_PHONE_WORDS}{_NO}$"),
    ("call_type", r"^((call|usage|event|record|service|cdr) )?(type|direction)( of call)?$|^type of call$|"
                  r"^(in out|incoming outgoing|call)$"),
    # money
    ("debit_credit", r"^(dr cr|cr dr|debit credit|credit debit|(txn|transaction) (type|nature))$"),
    ("payment_mode", r"^(payment |txn |transaction )?(mode|channel|instrument|narration|particulars|description|details|"
                     r"remarks?)( of payment)?$"),
    ("debit", r"^(debit|withdrawals?|dr|paid out)( (amt|amount))?( (inr|rs))?$"),
    ("credit", r"^(credit|deposits?|cr|paid in)( (amt|amount))?( (inr|rs))?$"),
    ("amount", r"\b(amount|amt)\b"),
    # when
    ("duration", r"\bdur(ation)?\b|\btalk ?time\b|^(call )?(seconds|secs?|minutes|mins?)$"),
    ("date", r"\bdates?\b|\b(timestamp|datetime|toc)\b|\w+ed on$"),
    ("time", r"\btime\b"),
    # where
    ("cell_id", r"\b(cell|site|tower|bts)( global)?( id| code| no| number)$|\b(cgi|ecgi|eci)\b|^(first )?cell$"),
    ("location", r"\b(tower|bts|location|place|address|area|city|village|site)\b|^(police )?station$"),
    # who and what
    ("vehicle", r"\bvehicle\b|\bnumber plate\b|\blicen[cs]e plate\b|\breg(istration|n)?( (no|number|mark))?$|"
                r"^(car|bike|truck)( (no|number))?$"),
    ("case_reference", rf"^(case|fir)( (no|number|ref|reference))?$"),
    ("person", r"\bname\b"),
    ("organization", r"^(organi[sz]ation|org|company|firm|employer|business)$"),
    ("phone", r"\b(phone|telephone|mobile|mob|msisdn|handset|whatsapp)\b|^(cell|contact|subscriber|alternate|tel|"
              r"customer|connection)( (no|number|num))$|^(contact|number|tel|mdn)$"),
    ("person", r"^(person|party|individual|suspect|accused|subscriber|customer|owner|holder|contact person|victim|"
               r"witness|complainant|associate)$"),
]
_RULES_RX = [(role, re.compile(rx)) for role, rx in _RULES]


def _norm(header: str) -> str:
    spaced = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", header or "")  # CallType -> Call Type
    return re.sub(r"[^a-z0-9]+", " ", spaced.lower()).strip()


def role_of(header: str) -> str | None:
    """The role a header names, or None when the wording is not known."""
    text = _norm(header)
    if not text:
        return None
    return next((role for role, rx in _RULES_RX if rx.search(text)), None)


# ------------------------------------------------------------------- header

def _looks_like_data(cells: list[str]) -> bool:
    """A header has words; a data row has numbers and dates."""
    return any(identifiers.phone(c) or _split_date(c, False)[0] or
               re.fullmatch(r"[\d.,+-]{3,}", c) for c in cells if c)


def _find_header(rows: list[tuple[int, list[str]]]) -> int | None:
    """Position of the header row. Telecom files start with title lines."""
    best, best_score = None, 0
    for i, (_, cells) in enumerate(rows[:60]):
        filled = [c for c in cells if c]
        if not filled or _looks_like_data(filled):
            continue
        score = len({r for r in map(role_of, filled) if r})
        if score > best_score:
            best, best_score = i, score
    if best is not None and (best_score >= 2 or best == 0 or len(rows[best][1]) == 1):
        return best
    return None if _looks_like_data([c for c in rows[0][1] if c]) else 0


def _unique(names: list[str]) -> list[str]:
    seen: dict[str, int] = {}
    out = []
    for i, name in enumerate(names):
        name = re.sub(r"\s+", " ", name).strip() or f"Column {i + 1}"
        seen[name] = seen.get(name, 0) + 1
        out.append(name if seen[name] == 1 else f"{name} ({seen[name]})")
    return out


# --------------------------------------------------------------- everything

def understand(table: Table, chosen: list[str | None] | None = None) -> None:
    """Fill in the header, the column names and the role of each column.

    ``chosen`` holds the investigator's own choice and replaces the guess.
    """
    at = _find_header(table.rows)
    if at is None:
        width = max(len(cells) for _, cells in table.rows[:200])
        table.columns = [f"Column {i + 1}" for i in range(width)]
    else:
        header = table.rows[at][1]
        width = max([len(header)] + [len(cells) for _, cells in table.rows[at + 1:at + 201]])
        table.header_row = table.rows[at][0]
        table.title = [" ".join(c for c in cells if c) for _, cells in table.rows[:at]]
        table.rows = table.rows[at + 1:]
        table.columns = _unique(header + [""] * (width - len(header)))

    if chosen is not None:
        table.roles = [(chosen[i] if i < len(chosen) else None) for i in range(width)]
        return

    roles: list[str | None] = [role_of(c) if table.header_row else None for c in table.columns]
    roles = _once_each(roles)
    _from_values(table, roles)
    table.roles = roles


def _once_each(roles: list[str | None]) -> list[str | None]:
    """Only the first column keeps a role that can be used once."""
    seen: set[str] = set()
    out: list[str | None] = []
    for r in roles:
        out.append("ignore" if r in seen and r not in REPEATABLE else r)
        if r:
            seen.add(r)
    if "phone" in seen and not seen & {"caller", "target"} and seen & {"callee", "other"}:
        # "Mobile No" next to "B Party": the record is about that mobile
        out[out.index("phone")] = "target"
    return out


def phone_columns(table: Table, roles: list[str | None]) -> list[int]:
    """Columns without a meaning whose values are nearly all mobile numbers."""
    found = []
    for i, role in enumerate(roles):
        if role is not None:
            continue
        values = [cells[i] for _, cells in table.rows[:300] if i < len(cells) and not identifiers.is_empty(cells[i])]
        if values and sum(map(identifiers.is_mobile, values)) >= 0.8 * len(values):
            found.append(i)
    return found


def _from_values(table: Table, roles: list[str | None]) -> None:
    unclear = phone_columns(table, roles)
    if len(unclear) != 1:
        return  # none, or several: which one called whom cannot be guessed
    has = set(roles)
    if has & {"caller", "target"} and not has & {"callee", "other"}:
        roles[unclear[0]] = "callee" if "caller" in has else "other"
    elif not has & {"caller", "callee", "target", "other", "phone"}:
        roles[unclear[0]] = "phone"


def kind_of(roles: list[str | None], title_phone: str | None = None, title_account: str | None = None) -> str | None:
    """calls | transfers | statement | towers | list, or None when nothing can
    be found. A statement lists what went in and out of one account."""
    has = set(roles)
    if {"caller", "callee"} <= has or {"target", "other"} <= has or (
            title_phone and has & {"other", "callee"}):
        return "calls"
    if {"from_account", "to_account"} <= has or {"account", "to_account"} <= has:
        return "transfers"
    if ("account" in has or title_account) and has & {"debit", "credit", "debit_credit"} and "date" in has:
        return "statement"
    if has & {"phone", "target", "caller"} and has & {"location", "cell_id"} and has & {"date", "time"}:
        return "towers"
    return "list" if has & FINDS_SOMETHING else None


def not_understood(table: Table) -> list[str]:
    """Columns with a header and values, but without a meaning."""
    if not table.header_row:
        return []
    return [table.columns[i] for i, role in enumerate(table.roles) if role is None and any(
        i < len(cells) and not identifiers.is_empty(cells[i]) for _, cells in table.rows[:300])]


def needs_choice(table: Table, kind: str | None) -> bool:
    """True when the investigator has to say what the columns mean."""
    if kind is None or len(phone_columns(table, table.roles)) > 1:
        return True
    # A list with one known column says nothing about who belongs to what.
    # The answer may be in the column that was not understood.
    known = [r for r in table.roles if r in FINDS_SOMETHING]
    return kind == "list" and len(known) == 1 and bool(not_understood(table))
