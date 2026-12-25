"""How findings speak of times and events. No internal numbers: a reader cannot
look up "event 51", but can look up a call on 3 Jul 2026 at 10:37."""

from __future__ import annotations


def when(t) -> str:
    return f"{t.day} {t:%b %Y, %H:%M}"


def lasting(minutes: float) -> str:
    """90 -> "90 minutes", 300 -> "5 hours", 57556 -> "40 days"."""
    if minutes < 120:
        n, unit = round(minutes), "minute"
    elif minutes < 48 * 60:
        n, unit = round(minutes / 60), "hour"
    else:
        n, unit = round(minutes / 1440), "day"
    return f"{n} {unit}{'' if n == 1 else 's'}"


def told(d, event) -> str:
    """What the record says, or else who and what."""
    if event.description:
        text = event.description.strip().rstrip(".")
        return text if len(text) <= 140 else text[:139].rsplit(" ", 1)[0] + " …"
    who = d.entities_by_id.get(event.entity_id) if event.entity_id else None
    what = event.event_type.replace("_", " ").lower()
    return f"{who.canonical_name}: {what}" if who else what
