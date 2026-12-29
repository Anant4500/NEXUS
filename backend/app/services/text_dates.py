"""Dates and times in running text: FIRs, statements, notes.

    2026-07-05 21:15          05/07/2026 at 21:15 hrs      5th July 2026, 9.15 pm
    05-07-2026 at about 2115 hrs      at 9 pm on 05.07.2026      July 5, 2026

Day before month, as in India. The time has to stand next to its date, with
nothing but words such as "at about" in between: a time further away may
belong to something else.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, time

_MONTHS = {m: i for i, m in enumerate(
    ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"), 1)}
_MONTH = (r"(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?|sept?(?:ember)?|"
          r"oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)")
_DATE = re.compile(
    r"(?<![\w/.-])(?:"
    r"(?P<y1>\d{4})-(?P<m1>\d{1,2})-(?P<d1>\d{1,2})"
    r"|(?P<d2>\d{1,2})(?P<sep>[/.-])(?P<m2>\d{1,2})(?P=sep)(?P<y2>\d{4})"
    rf"|(?P<d3>\d{{1,2}})(?:st|nd|rd|th)?(?:\s+of)?[\s-]*(?P<m3>{_MONTH})\.?,?[\s-]*(?P<y3>\d{{4}})"
    rf"|(?P<m4>{_MONTH})\.?\s+(?P<d4>\d{{1,2}})(?:st|nd|rd|th)?,?\s+(?P<y4>\d{{4}})"
    r")(?![\d/-])", re.I)

# "2115" and "9" are times only with "hrs" or "pm" behind them
_HALF = r"[ap]\.?\s?m\b\.?"
_HRS = r"(?:hrs|hours|hr)\b\.?"
_CLOCK = (rf"(?:(?P<h>\d{{1,2}})[:.](?P<mi>\d{{2}})(?:[:.](?P<s>\d{{2}}))?(?!\d)\s*(?P<half>{_HALF})?(?:\s*{_HRS})?"
          rf"|(?P<h2>\d{{2}})(?P<mi2>\d{{2}})\s*{_HRS}"
          rf"|(?P<h3>\d{{1,2}})\s*(?P<half3>{_HALF}))")
_WORDS = r"(?:(?:at|around|about|approx(?:imately)?\.?|nearly|by|time|between|from)\b\.?[\s:]*)*"
_AFTER = re.compile(rf"(?:T|[\s,;(@–-]*{_WORDS}){_CLOCK}", re.I)
_BEFORE = re.compile(rf"(?<![\d:.]){_CLOCK}[\s,]*(?:on|dated?|of)?[\s,]*$", re.I)
_BIRTH = re.compile(r"\b(?:born|birth|d\.?o\.?b\.?)\b[^.;]{0,15}$", re.I)


@dataclass(frozen=True)
class Moment:
    start: int
    end: int
    day: date
    clock: time | None

    @property
    def stamp(self) -> str:
        """"2026-07-05 21:15", or "05/07/2026" when no time is given."""
        if self.clock is None:
            return f"{self.day:%d/%m/%Y}"
        return f"{self.day.isoformat()} {self.clock:%H:%M:%S}" if self.clock.second else f"{self.day.isoformat()} {self.clock:%H:%M}"


def _clock(m: re.Match | None) -> time | None:
    if m is None:
        return None
    hour = int(m["h"] or m["h2"] or m["h3"])
    minute, second = int(m["mi"] or m["mi2"] or 0), int(m["s"] or 0)
    half = (m["half"] or m["half3"] or "")[:1].lower()
    if half:
        if not 1 <= hour <= 12:
            half = ""  # "21:15 pm" is written now and then
        elif half == "p":
            hour = hour % 12 + 12
        else:
            hour %= 12
    try:
        return time(hour, minute, second)
    except ValueError:
        return None


def find(text: str) -> list[Moment]:
    """Every date in the text, with the time that stands next to it."""
    found: list[Moment] = []
    for m in _DATE.finditer(text):
        i = next(n for n in "1234" if m[f"y{n}"])
        month = m[f"m{i}"]
        try:
            day = date(int(m[f"y{i}"]), int(month) if month.isdigit() else _MONTHS[month[:3].lower()], int(m[f"d{i}"]))
        except ValueError:
            continue
        if not 1900 <= day.year <= 2100 or _BIRTH.search(text[max(0, m.start() - 40):m.start()]):
            continue
        start, end = m.start(), m.end()
        after = _AFTER.match(text, end)
        clock = _clock(after)
        if clock is not None:
            end = after.end()
        else:
            left = found[-1].end if found else 0
            before = _BEFORE.search(text[left:start])
            clock = _clock(before)
            if clock is not None:
                start = left + before.start()
        found.append(Moment(start, end, day, clock))
    return found


def main_moment(text: str) -> Moment | None:
    """The date a sentence is about: the first one with a time, else the first."""
    found = find(text)
    return next((m for m in found if m.clock), found[0] if found else None)


def without_dates(text: str) -> str:
    for m in reversed(find(text)):
        text = text[:m.start] + text[m.end:]
    return text
