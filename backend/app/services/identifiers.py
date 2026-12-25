"""Phone, vehicle and account numbers in one standard form.

The same phone can be written ``9822044117``, ``+91 98220 44117`` or
``098220-44117``. Everything that reads evidence turns numbers into one form
here, so that the same number is always the same item in a case.
"""

from __future__ import annotations

import re
from decimal import Decimal

# Values people type when they have nothing to write.
EMPTY_VALUES = {"", "-", "--", "na", "n/a", "n.a.", "nil", "null", "none", "nan",
                "unknown", "not available", "not known", "#n/a"}

_SCIENTIFIC = re.compile(r"\d(?:\.(\d+))?[eE]\+?(\d+)")

# -- in running text -------------------------------------------------------
PHONE_PATTERN = r"(?:(?:\+|00)?91[\s-]?|0)?[6-9]\d{4}[\s-]?\d{5}"
RE_PHONE = re.compile(rf"(?<![\d+]){PHONE_PATTERN}(?!\d)")

_STATES = ("AN|AP|AR|AS|BR|CG|CH|DD|DL|DN|GA|GJ|HP|HR|JH|JK|KA|KL|LA|LD|MH|ML|MN|MP|MZ|"
           "NL|OD|OR|PB|PY|RJ|SK|TN|TR|TS|TG|UK|UA|UP|WB")
_MONTHS = "JAN|FEB|MAR|APR|MAY|JUN|JUL|AUG|SEP|OCT|NOV|DEC"
# MH12AB1234, or with separators MH-12-AB-1234 / MH 12 AB 1234. The spaced form
# needs a real state code and no month, so "OR 12 MAY 2026" is not a vehicle.
VEHICLE_PATTERN = (r"[A-Z]{2}\d{1,2}[A-Z]{1,2}\d{3,4}"
                   rf"|(?:{_STATES})[\s-]?\d{{1,2}}[\s-]?(?!(?:{_MONTHS})\b)[A-Z]{{1,3}}[\s-]?\d{{4}}")
RE_VEHICLE = re.compile(rf"(?<![A-Z0-9])(?:{VEHICLE_PATTERN})(?!\d)")

RE_ACCOUNT = re.compile(r"(?<![A-Z0-9])[A-Z]{2,5}\d{4,6}(?!\d)")
# Real account numbers are plain digits, so in text they count only after
# the words "account" or "A/c".
RE_ACCOUNT_NAMED = re.compile(
    r"\b(?:a/c|acct|account)\b\.?\s*(?:no\.?|number|num\.?)?\s*[:#-]?\s*(\d{9,18})(?!\d)", re.I)


def is_empty(value) -> bool:
    return str(value if value is not None else "").strip().casefold() in EMPTY_VALUES


def _plain(value) -> str:
    """Undo what spreadsheets do to numbers: ``="98.."``, ``'98..``, ``98...0``."""
    s = str(value if value is not None else "").strip().strip("='\"").strip()
    return re.sub(r"(?<=\d)\.0+$", "", s)


def is_shortened(value) -> bool:
    """True for ``9.82E+09``: Excel dropped digits that cannot be recovered."""
    m = _SCIENTIFIC.fullmatch(_plain(value))
    return bool(m) and len(m.group(1) or "") < int(m.group(2))


def _digits_source(value) -> str | None:
    s = _plain(value)
    if _SCIENTIFIC.fullmatch(s):
        return None if is_shortened(s) else str(int(Decimal(s)))
    return s


def phone(value) -> str | None:
    """The standard form of a phone number, or None if it is not one.

    Indian mobiles become ten digits, landlines keep their ``0`` and area
    code, and foreign numbers keep their ``+`` and country code.
    """
    s = _digits_source(value)
    if s is None or re.search(r"[^\d\s+().-]", s):
        return None
    international = s.lstrip("( ").startswith("+")
    d = re.sub(r"\D", "", s)
    if d.startswith("00"):
        international, d = True, d[2:]
    if len(d) == 13 and d.startswith("091"):
        d = d[1:]
    if len(d) == 12 and d.startswith("91"):
        return d[2:] if d[2] in "6789" else "0" + d[2:]
    if international:
        return "+" + d if 8 <= len(d) <= 15 else None
    if len(d) == 11 and d[0] == "0":
        return d[1:] if d[1] in "6789" else d
    if len(d) == 10:
        return d if d[0] in "6789" else ("0" + d if d[0] != "0" else None)
    return None


def is_mobile(value) -> bool:
    p = phone(value)
    return p is not None and len(p) == 10


def is_service_number(value) -> bool:
    """Bank and company senders (``AD-HDFCBK``) and short codes (``121``)."""
    s = _plain(value)
    if re.fullmatch(r"\+?\d{2,8}", s):
        return True
    return bool(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9 ._&-]{2,24}", s)) and bool(re.search(r"[A-Za-z]", s))


def vehicle(value) -> str:
    return re.sub(r"[\s-]+", "", _plain(value)).upper()


def account(value) -> str | None:
    """An account number or UPI id, or None for text such as ``CASH``."""
    s = _digits_source(value)
    if s is None:
        return None
    if re.fullmatch(r"[\w.+-]{2,}@[A-Za-z][\w.-]*", s):
        return s.lower()
    s = re.sub(r"[\s-]+", "", s).upper()
    return s if re.fullmatch(r"[A-Z0-9*]{4,34}", s) and sum(c.isdigit() for c in s) >= 4 else None


def canonical(entity_type: str, name: str) -> str:
    """The standard form of a name of this type (unchanged for people etc.)."""
    if entity_type == "phone":
        return phone(name) or name
    if entity_type == "vehicle":
        return vehicle(name) if RE_VEHICLE.fullmatch(name.strip().upper()) else name
    if entity_type == "account":
        return account(name) or name
    return name
