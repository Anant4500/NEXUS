"""Phase 2 (work item C): the per-entity intelligence profile.

``GET /cases/{id}/entities/{eid}`` resolves ONE confirmed entity to
everything the case knows about it — connections (with provenance back to
source document/snippet), evidence + structured claims, timeline events,
locations (coordinates only from confirmed Location rows, never guessed),
findings involving it, and computed metrics (degree, distinct documents,
first/last seen, time span). Confirmed data only; the case's analysis
freshness (state + graph_version) travels with the profile so the UI can
mark it stale (work item E).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..core.errors import ApiError, not_found
from .entity_resolution import normalize_multilingual
from ..models import (Case, Entity, EntityCandidate, Evidence,
                      EvidenceClaim, GraphFinding, Location, Relationship,
                      TimelineEvent)
from ..repositories.case_repository import entity_ref, rows_by_id
from ..repositories.document_repository import filenames
from .case_analysis import _stage4_state

_UTC = timezone.utc
_MIN_UTC = datetime.min.replace(tzinfo=_UTC)


def _ts_key(t: datetime | None):
    """Chronological sort key that never mixes naive/aware datetimes."""
    if t is None:
        return (True, _MIN_UTC)
    return (False, t.astimezone(_UTC))


def _require_entity(db: Session, case_id: int, entity_id: int) -> Entity:
    entity = db.get(Entity, entity_id)
    if entity is not None:
        if entity.case_id == case_id:
            return entity
        # A confirmed entity from another case is simply not in this case —
        # case-scoped isolation (do NOT fall through to the candidate check,
        # which shares the id space and would misreport a 400).
        not_found("ENTITY_NOT_FOUND", f"Entity {entity_id} not found in this case.")
    cand = db.get(EntityCandidate, entity_id)
    if cand is not None and cand.case_id == case_id:
        raise ApiError("ENTITY_NOT_CONFIRMED",
                       f"Entity id {entity_id} is an extraction candidate "
                       f"(status {cand.status}), not a confirmed entity. "
                       "The profile uses confirmed entities only.", 400)
    not_found("ENTITY_NOT_FOUND", f"Entity {entity_id} not found in this case.")


@dataclass
class _Places:
    """The places of one entity, each of them once.

    Coordinates only ever come from the Location rows of the case. Those are
    found by their normalized name, the same rule the geospatial engine uses;
    of several rows with one name the first counts."""
    rows: dict[str, Location]
    found: dict[str, dict] = field(default_factory=dict)

    def __post_init__(self) -> None:
        self._by_id = {row.id: row for row in self.rows.values()}

    @classmethod
    def of_case(cls, db: Session, case_id: int) -> "_Places":
        rows: dict[str, Location] = {}
        for loc in db.scalars(select(Location).where(Location.case_id == case_id)):
            key = normalize_multilingual(loc.name or "")
            if key:
                rows.setdefault(key, loc)
        return cls(rows)

    def name_of(self, location_id: int | None) -> str | None:
        row = self._by_id.get(location_id)
        return row.name if row else None

    def note(self, name: str | None) -> None:
        key = normalize_multilingual(name) if name else None
        if not key:
            return
        row = self.rows.get(key)
        self.found.setdefault(key, {
            "name": row.name if row else name,
            "latitude": row.latitude if row else None,
            "longitude": row.longitude if row else None,
        })

    def listed(self) -> list[dict]:
        return sorted(self.found.values(), key=lambda place: place["name"])


def _other_end(r: Relationship, entity_id: int) -> int:
    return r.target_entity_id if r.source_entity_id == entity_id else r.source_entity_id


def _connection(r: Relationship, entity_id: int, peer: Entity | None) -> dict:
    meta = r.meta or {}
    return {
        "relationship_id": r.id,
        "relationship_type": r.relationship_type,
        "direction": "outgoing" if r.source_entity_id == entity_id else "incoming",
        "confidence": r.confidence,
        "peer": entity_ref(peer) if peer else None,
        "provenance": {
            "document_id": meta.get("source_document_id"),
            "location": meta.get("source_location"),
            "snippet": meta.get("source_snippet"),
            "extraction_method": meta.get("extraction_method"),
            "evidence_id": meta.get("source_evidence_id"),
        },
    }


def _claims_out(claims: list[EvidenceClaim], objects: dict[int, Entity], places: _Places) -> list[dict]:
    """Dated claims first, in the order of their time."""
    return [{
        "id": c.id,
        "predicate": c.predicate,
        "object_value": c.object_value,
        "object_entity": entity_ref(objects[c.object_entity_id]) if c.object_entity_id in objects else None,
        "event_time": c.event_time.isoformat() if c.event_time else None,
        "original_text": c.original_text,
        "language": c.language,
        "location": places.name_of(c.location_id),
    } for c in sorted(claims, key=lambda c: _ts_key(c.event_time) + (c.id,))]


def _events_out(events: list[TimelineEvent], claims: list[EvidenceClaim], places: _Places) -> list[dict]:
    out = [{
        "id": ev.id,
        "event_type": ev.event_type,
        "timestamp": ev.timestamp.isoformat() if ev.timestamp else None,
        "location": places.name_of(ev.location_id),
        "description": ev.description,
        "evidence_id": ev.evidence_id,
    } for ev in events]
    # sightings from statements; -id, because they are kept as claims
    out += [{
        "id": -c.id,
        "event_type": "sighting",
        "timestamp": c.event_time.isoformat(),
        "location": places.name_of(c.location_id) or c.object_value,
        "description": c.original_text,
        "evidence_id": c.evidence_id,
    } for c in claims if c.event_time]
    return sorted(out, key=lambda e: (e["timestamp"] is None, e["timestamp"] or "", e["id"]))


def _note_places(places: _Places, entity: Entity, rels: list[Relationship], peers: dict[int, Entity],
                 mentions: list[EvidenceClaim], objects: dict[int, Entity], events: list[TimelineEvent]) -> None:
    """Every place the entity is connected with. The order matters only for a
    name without a Location row: it is shown as it was first met."""
    if entity.entity_type == "location":
        places.note(entity.canonical_name)
    for c in mentions:
        if c.location_id:
            places.note(places.name_of(c.location_id))
        elif c.predicate in ("was_at", "present_at", "located_at"):
            obj = objects.get(c.object_entity_id)
            places.note(obj.canonical_name if obj else c.object_value)
    for r in rels:
        peer = peers.get(_other_end(r, entity.id))
        if r.relationship_type == "LOCATED_AT" and peer is not None and peer.entity_type == "location":
            places.note(peer.canonical_name)
    for ev in events:
        places.note(places.name_of(ev.location_id))


def _findings_out(db: Session, case_id: int, entity_id: int, version: str) -> list[dict]:
    rows = db.scalars(select(GraphFinding).where(GraphFinding.case_id == case_id))
    out = [{
        "id": f.id,
        "finding_type": f.finding_type,
        "title": f.title,
        "graph_version": f.graph_version,
        "stale": f.graph_version != version,
        "status": f.status,
    } for f in rows if entity_id in (f.involved_entity_ids or [])]
    return sorted(out, key=lambda f: (f["stale"], f["id"]))


def _metrics(degree: int, documents: int, stamps: list[datetime]) -> dict:
    first, last = (min(stamps), max(stamps)) if stamps else (None, None)
    return {
        "degree": degree,
        "documents": documents,
        "first_seen": first.isoformat() if first else None,
        "last_seen": last.isoformat() if last else None,
        "time_span_hours": round((last - first).total_seconds() / 3600.0, 2) if stamps else None,
    }


def entity_profile(db: Session, case: Case, entity_id: int) -> dict:
    entity = _require_entity(db, case.id, entity_id)
    state = _stage4_state(db, case)

    # ---------------- what the case holds about it (confirmed data only) --
    rels = db.scalars(select(Relationship).where(
        Relationship.case_id == case.id,
        (Relationship.source_entity_id == entity.id)
        | (Relationship.target_entity_id == entity.id))).all()
    mentions = db.scalars(select(EvidenceClaim).where(
        EvidenceClaim.case_id == case.id,
        (EvidenceClaim.subject_entity_id == entity.id)
        | (EvidenceClaim.object_entity_id == entity.id))).all()
    claims = [c for c in mentions if c.subject_entity_id == entity.id]
    events = sorted(db.scalars(select(TimelineEvent).where(
        TimelineEvent.case_id == case.id, TimelineEvent.entity_id == entity.id)),
        key=lambda e: _ts_key(e.timestamp) + (e.id,))

    # ---------------- the rows these point to ------------------------------
    peers = rows_by_id(db, Entity, {_other_end(r, entity.id) for r in rels} - {entity.id})
    objects = rows_by_id(db, Entity, {c.object_entity_id for c in claims if c.object_entity_id})
    connections = sorted((_connection(r, entity.id, peers.get(_other_end(r, entity.id))) for r in rels),
                         key=lambda c: (c["direction"], c["relationship_type"], c["relationship_id"]))
    sources = [c["provenance"] for c in connections]
    evidence = rows_by_id(db, Evidence, {
        *(s["evidence_id"] for s in sources if s["evidence_id"]),
        *(c.evidence_id for c in mentions),
        *(ev.evidence_id for ev in events if ev.evidence_id)})
    doc_names = filenames(db, sorted({
        *(s["document_id"] for s in sources if s["document_id"]),
        *(e.document_id for e in evidence.values() if e.document_id)}))
    claims_by_evidence: dict[int, list[EvidenceClaim]] = {}
    for c in mentions:
        claims_by_evidence.setdefault(c.evidence_id, []).append(c)

    places = _Places.of_case(db, case.id)
    _note_places(places, entity, rels, peers, mentions, objects, events)

    return {
        "entity": {"id": entity.id, "case_id": entity.case_id,
                   "entity_type": entity.entity_type,
                   "canonical_name": entity.canonical_name,
                   "metadata": entity.meta,
                   "created_at": entity.created_at},
        "connections": connections,
        "evidence": [
            {"id": e.id, "evidence_type": e.evidence_type,
             "description": e.description, "confidence": e.confidence,
             "document_id": e.document_id,
             "document": doc_names.get(e.document_id) if e.document_id else None,
             "claims": _claims_out(claims_by_evidence.get(e.id, []), objects, places)}
            for _, e in sorted(evidence.items())],
        "claims": _claims_out(claims, objects, places),
        "events": _events_out(events, claims, places),
        "locations": places.listed(),
        "findings": _findings_out(db, case.id, entity.id, state["graph_version"]),
        "metrics": _metrics(len(rels), len(doc_names), [
            *(c.event_time for c in claims if c.event_time), *(ev.timestamp for ev in events if ev.timestamp)]),
        "analysis": {key: state[key] for key in ("state", "graph_version", "reason", "analyzed")},
    }
