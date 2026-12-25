"""Timeline intelligence (stage 4) — confirmed timeline events only.

Deterministic patterns over the case's confirmed `timeline_event` rows
(events without timestamps are counted and reported, never guessed at):

EVENT_OVERLAP
    Two confirmed events sharing the same timestamp, from different files.
    (One row of a call record gives a call and a place at the same moment;
    that is one record, not a coincidence.) If both are
    attributed to the same confirmed entity they overlap for that entity;
    if NEITHER is attributed, they are reported as concurrent case-level
    records (stated explicitly — no entity link is implied).

TEMPORAL_PROXIMITY
    Two confirmed events for the same confirmed entity with
    0 < interval <= PROXIMITY_MINUTES, from different files.

EVENT_SEQUENCE
    The most active attributed entity (>= 3 dated events; ties by id) —
    its events in chronological order with the computed intervals between
    consecutive events.

TIMELINE_GAP
    Consecutive confirmed events (case-level chronological order) with a
    gap greater than GAP_HOURS on both sides — reported as "potential
    investigation gap". A gap is never described as suspicious.

Every result carries event ids, entity ids, time values, the computed
interval, the analysis method and a deterministic explanation.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

from .data import Stage4Data
from .wording import lasting, told, when

PROXIMITY_MINUTES = 30.0   # documented proximity window
GAP_HOURS = 12.0           # documented "notable" gap threshold
MAX_SEQUENCE_EVENTS = 6    # bounded sequence length
# most results of each kind, so that one kind cannot crowd out the others
MOST = {"EVENT_OVERLAP": 5, "TEMPORAL_PROXIMITY": 5, "EVENT_SEQUENCE": 1,
        "TIMELINE_GAP": 5}


@dataclass
class TimelineResult:
    timeline_type: str
    title: str
    summary: str
    explanation: list[str]
    event_ids: list[int] = field(default_factory=list)
    entity_ids: list[int] = field(default_factory=list)
    interval_minutes: float | None = None
    details: dict = field(default_factory=dict)


METHOD = ("timeline-analysis v1 (confirmed timeline_event rows; "
          "overlap = identical timestamps, proximity <= "
          f"{PROXIMITY_MINUTES:.0f} min, gap > {GAP_HOURS:.0f} h)")


def _same_file(files: dict, a, b) -> bool:
    file = files.get(a.evidence_id)
    return file is not None and file == files.get(b.evidence_id)


def analyze_timeline(d: Stage4Data) -> tuple[list[TimelineResult], dict]:
    events = sorted(d.dated_events, key=lambda e: (e.timestamp, e.id))
    meta = {
        "events_total": len(d.events),
        "events_with_timestamp": len(events),
        "events_without_timestamp": len(d.events) - len(events),
        "insufficient": len(events) < 2,
    }
    if len(events) < 2:
        return [], meta

    out: list[TimelineResult] = []
    files = {v.id: v.document_id for v in d.evidence}

    # --------------------------------------------- EVENT_OVERLAP
    by_time: dict[datetime, list] = {}
    for ev in events:
        by_time.setdefault(ev.timestamp, []).append(ev)
    for ts in sorted(by_time):
        group = sorted(by_time[ts], key=lambda e: e.id)
        if len(group) < 2:
            continue
        shared_entity = None
        if all(e.entity_id is not None for e in group) \
                and len({e.entity_id for e in group}) == 1:
            shared_entity = group[0].entity_id
        elif all(e.entity_id is None for e in group):
            shared_entity = None  # case-level concurrency, stated as such
        else:
            # mixed attribution — report per pair only when same entity
            for i in range(len(group)):
                for j in range(i + 1, len(group)):
                    if group[i].entity_id is not None and \
                            group[i].entity_id == group[j].entity_id \
                            and not _same_file(files, group[i], group[j]):
                        _emit_overlap(out, d, group[i], group[j],
                                      group[i].entity_id)
            continue
        for i in range(len(group)):
            for j in range(i + 1, len(group)):
                if not _same_file(files, group[i], group[j]):
                    _emit_overlap(out, d, group[i], group[j], shared_entity)

    # ------------------------------------------ TEMPORAL_PROXIMITY
    by_entity: dict[int, list] = {}
    for ev in events:
        if ev.entity_id is not None:
            by_entity.setdefault(ev.entity_id, []).append(ev)
    for entity_id in sorted(by_entity):
        evs = by_entity[entity_id]
        pairs = []
        for i in range(len(evs)):
            for j in range(i + 1, len(evs)):
                dt = abs((evs[j].timestamp - evs[i].timestamp).total_seconds()) / 60.0
                if dt > PROXIMITY_MINUTES:
                    break  # sorted by time: the rest is even further away
                if dt > 0 and not _same_file(files, evs[i], evs[j]):
                    pairs.append((dt, evs[i], evs[j]))
        pairs.sort(key=lambda p: (p[0], p[1].id, p[2].id))
        for dt, a, b in pairs[:3]:  # top-3 closest per entity
            name = d.entities_by_id[entity_id].canonical_name
            out.append(TimelineResult(
                timeline_type="TEMPORAL_PROXIMITY",
                title=(f"{lasting(dt).capitalize()} apart in two records: "
                       f"{name}, {when(a.timestamp)}"),
                summary=(f"{told(d, a)}. {lasting(dt).capitalize()} later: "
                         f"{told(d, b)}."),
                explanation=[
                    f"{when(a.timestamp)}: {told(d, a)}.",
                    f"{when(b.timestamp)}: {told(d, b)}.",
                    f"Two different records at most "
                    f"{PROXIMITY_MINUTES:.0f} minutes apart are shown here.",
                    "Temporal proximity is an analytical observation, not "
                    "an inference of intent."],
                event_ids=[a.id, b.id], entity_ids=[entity_id],
                interval_minutes=round(dt, 1),
                details={"window_minutes": PROXIMITY_MINUTES,
                         "events": {"a": a.id, "b": b.id}}))

    # --------------------------------------------- EVENT_SEQUENCE
    if by_entity:
        focal_id = max(by_entity, key=lambda k: (len(by_entity[k]), -k))
        if len(by_entity[focal_id]) >= 3:
            name = d.entities_by_id[focal_id].canonical_name
            seq = by_entity[focal_id][:MAX_SEQUENCE_EVENTS]
            intervals = [
                round((b.timestamp - a.timestamp).total_seconds() / 60.0, 1)
                for a, b in zip(seq, seq[1:])]
            out.append(TimelineResult(
                timeline_type="EVENT_SEQUENCE",
                title=f"Event sequence: {name}",
                summary=(f"The first {len(seq)} dated events of {name}, "
                         f"from {when(seq[0].timestamp)} to "
                         f"{when(seq[-1].timestamp)}."),
                explanation=[
                    f"Chronological sequence of the {len(seq)} confirmed "
                    f"events attributed to {name}:"
                    + " | ".join(f"{when(e.timestamp)}: {told(d, e)}"
                                 for e in seq),
                    "Intervals between consecutive events: "
                    + (", ".join(f"{x:.0f} min" for x in intervals)
                       if intervals else "n/a"),
                    "Sequence is descriptive (confirmed order), not "
                    "causal."],
                event_ids=[e.id for e in seq], entity_ids=[focal_id],
                interval_minutes=round(
                    (seq[-1].timestamp - seq[0].timestamp).total_seconds() / 60.0, 1),
                details={"intervals_minutes": intervals,
                         "max_events": MAX_SEQUENCE_EVENTS}))

    # --------------------------------------------- TIMELINE_GAP
    gaps: list[tuple[float, int, int]] = []
    for a, b in zip(events, events[1:]):
        gap_h = (b.timestamp - a.timestamp).total_seconds() / 3600.0
        if gap_h > GAP_HOURS:
            gaps.append((gap_h, a.id, b.id))
    gaps.sort(key=lambda g: (-g[0], g[1]))
    for gap_h, a_id, b_id in gaps[:5]:
        a = next(e for e in events if e.id == a_id)
        b = next(e for e in events if e.id == b_id)
        out.append(TimelineResult(
            timeline_type="TIMELINE_GAP",
            title=(f"Potential investigation gap: nothing for "
                   f"{lasting(gap_h * 60)} after {when(a.timestamp)}"),
            summary=(f"Nothing with a date is recorded between "
                     f"{when(a.timestamp)} and {when(b.timestamp)}."),
            explanation=[
                f"Last record before the gap, {when(a.timestamp)}: "
                f"{told(d, a)}.",
                f"Next record, {when(b.timestamp)}: {told(d, b)}.",
                f"Gaps longer than {GAP_HOURS:.0f} hours are shown here.",
                "This is a potential investigation gap — it describes "
                "coverage of the confirmed record, not suspicious "
                "activity."],
            event_ids=[a_id, b_id],
            entity_ids=[x for x in (a.entity_id, b.entity_id) if x],
            interval_minutes=round(gap_h * 60.0, 1),
            details={"gap_hours": round(gap_h, 2),
                     "threshold_hours": GAP_HOURS,
                     "events": {"before": a_id, "after": b_id}}))

    order = {"EVENT_OVERLAP": 0, "TEMPORAL_PROXIMITY": 1,
             "EVENT_SEQUENCE": 2, "TIMELINE_GAP": 3}
    out.sort(key=lambda r: order[r.timeline_type])  # each kind keeps its order
    kept: dict[str, int] = {}
    shown = []
    for r in out:
        kept[r.timeline_type] = kept.get(r.timeline_type, 0) + 1
        if kept[r.timeline_type] <= MOST[r.timeline_type]:
            shown.append(r)
    return shown, meta


def _emit_overlap(out, d, a, b, shared_entity) -> None:
    moment = when(a.timestamp)
    if shared_entity is not None:
        name = d.entities_by_id[shared_entity].canonical_name
        title = f"Same moment in two records: {name}, {moment}"
        scope = f"Both are about {name}"
    else:
        title = f"Same moment in two records: {moment}"
        scope = "Neither names a common person or number"
    out.append(TimelineResult(
        timeline_type="EVENT_OVERLAP",
        title=title,
        summary=f"{told(d, a)}. At the same time: {told(d, b)}.",
        explanation=[
            f"{moment}: {told(d, a)}.",
            f"{moment}: {told(d, b)}.",
            f"{scope}. Whether they describe the same moment requires "
            "investigator review."],
        event_ids=[a.id, b.id],
        entity_ids=[shared_entity] if shared_entity else [],
        interval_minutes=0.0,
        details={"events": {"a": a.id, "b": b.id},
                 "shared_entity": shared_entity}))
