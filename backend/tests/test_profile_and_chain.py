"""What the page of one entity, and the evidence behind one finding, say in the
odd cases: a record that is gone, two places with one name, an event without a
time. Written before those two functions were taken apart, so that they keep
giving the same answer.
"""

from __future__ import annotations

from datetime import datetime, timezone

import pytest

from app.core.database import SessionLocal
from app.models import (Case, Document, Entity, Evidence, EvidenceClaim, GraphFinding, Location, Relationship,
                        TimelineEvent)
from app.services.entity_profile import entity_profile
from app.services.investigation_intelligence.finding_service import finding_evidence_chain

NINE, TEN = datetime(2026, 7, 3, 9, 0, tzinfo=timezone.utc), datetime(2026, 7, 3, 10, 30, tzinfo=timezone.utc)
GONE = 9_999_999


@pytest.fixture()
def rows():
    """An invented case, written straight into the database and not kept."""
    with SessionLocal() as db:
        def add(model, **values):
            row = model(**values)
            db.add(row)
            db.flush()
            return row

        case = add(Case, case_number="TEST-PROFILE-01", title="Invented", is_synthetic=True)
        own = {"case_id": case.id}
        file = add(Document, filename="note.txt", file_type="txt", processing_status="PROCESSED", **own)
        ravi, mira, pune = (add(Entity, entity_type=kind, canonical_name=name, **own) for kind, name in (
            ("person", "Ravi Test"), ("person", "Mira Test"), ("location", "Pune Test")))
        place = add(Location, name="Pune Test", latitude=18.5, longitude=73.8, **own)
        twin = add(Location, name="pune test", latitude=1.0, longitude=2.0, **own)
        paper = add(Evidence, evidence_type="statement", description="A note", confidence=0.8, document_id=file.id, **own)
        loose = add(Evidence, evidence_type="item", description="No file", **own)
        seen = add(Relationship, source_entity_id=ravi.id, target_entity_id=pune.id, relationship_type="LOCATED_AT",
                   confidence=0.7, **own, meta={
                       "source_document_id": file.id, "source_evidence_id": paper.id, "source_location": {"line": 2},
                       "source_snippet": "Ravi in Pune", "extraction_method": "rule"})
        add(Relationship, source_entity_id=mira.id, target_entity_id=ravi.id, relationship_type="CALLED", **own)
        was_at, elsewhere, about_him = (add(EvidenceClaim, evidence_id=paper.id, **own, **claim) for claim in (
            {"subject_entity_id": ravi.id, "predicate": "was_at", "object_entity_id": pune.id, "location_id": place.id,
             "event_time": TEN, "original_text": "Ravi was in Pune", "language": "en"},
            {"subject_entity_id": ravi.id, "predicate": "was_at", "object_value": "Nashik Test", "location_id": twin.id},
            {"subject_entity_id": mira.id, "predicate": "knows", "object_entity_id": ravi.id}))
        dated = add(TimelineEvent, event_type="call", timestamp=NINE, entity_id=ravi.id, location_id=place.id,
                    evidence_id=loose.id, description="A call", **own)
        undated = add(TimelineEvent, event_type="note", entity_id=ravi.id, location_id=twin.id, **own)
        finding = add(GraphFinding, finding_type="CONTRADICTION", title="T", summary="S", analysis_method="m",
                      graph_version="old", involved_entity_ids=[mira.id, ravi.id, GONE, mira.id],
                      supporting_relationship_ids=[seen.id, GONE], supporting_evidence_ids=[loose.id, paper.id, GONE],
                      **own)
        empty = add(GraphFinding, finding_type="INVESTIGATION_GAP", title="E", summary="S", analysis_method="m",
                    graph_version="old", **own)
        yield {"db": db, "case": case, "file": file, "ravi": ravi, "mira": mira, "pune": pune, "paper": paper,
               "loose": loose, "seen": seen, "was_at": was_at, "elsewhere": elsewhere, "about_him": about_him,
               "dated": dated, "undated": undated, "finding": finding, "empty": empty}
        db.rollback()


def ref(entity) -> dict:
    return {"id": entity.id, "entity_type": entity.entity_type, "canonical_name": entity.canonical_name}


def test_the_page_of_a_person(rows):
    r = rows
    page = entity_profile(r["db"], r["case"], r["ravi"].id)

    assert list(page) == ["entity", "connections", "evidence", "claims", "events", "locations", "findings", "metrics",
                          "analysis"]
    assert [(c["direction"], c["relationship_type"], c["peer"]) for c in page["connections"]] == [
        ("incoming", "CALLED", ref(r["mira"])), ("outgoing", "LOCATED_AT", ref(r["pune"]))]
    assert page["connections"][0]["provenance"] == dict.fromkeys(
        ("document_id", "location", "snippet", "extraction_method", "evidence_id"))
    assert page["connections"][1]["provenance"] == {
        "document_id": r["file"].id, "location": {"line": 2}, "snippet": "Ravi in Pune", "extraction_method": "rule",
        "evidence_id": r["paper"].id}

    # dated before undated; a claim about him is under the evidence only
    assert [c["id"] for c in page["claims"]] == [r["was_at"].id, r["elsewhere"].id]
    assert page["claims"][0] == {
        "id": r["was_at"].id, "subject_entity": ref(r["ravi"]), "predicate": "was_at", "object_value": None, "object_entity": ref(r["pune"]),
        "event_time": TEN.isoformat(), "original_text": "Ravi was in Pune", "language": "en", "location": "Pune Test"}
    assert [(e["id"], e["document"], [c["id"] for c in e["claims"]]) for e in page["evidence"]] == [
        (r["paper"].id, "note.txt", [r["was_at"].id, r["elsewhere"].id, r["about_him"].id]), (r["loose"].id, None, [])]
    assert page["evidence"][0]["claims"][2]["subject_entity"] == ref(r["mira"])
    # only his own claims know the entity they speak of
    assert page["evidence"][0]["claims"][2]["object_entity"] is None

    # of two places with one name the first one counts, the other has none
    assert page["claims"][1]["location"] is None
    assert page["locations"] == [{"name": "Pune Test", "latitude": 18.5, "longitude": 73.8}]

    assert [(e["id"], e["event_type"], e["timestamp"], e["location"]) for e in page["events"]] == [
        (r["dated"].id, "call", NINE.isoformat(), "Pune Test"),
        (-r["was_at"].id, "sighting", TEN.isoformat(), "Pune Test"),
        (r["undated"].id, "note", None, None)]
    assert [(f["id"], f["stale"]) for f in page["findings"]] == [(r["finding"].id, True)]
    assert page["metrics"] == {"degree": 2, "documents": 1, "first_seen": NINE.isoformat(), "last_seen": TEN.isoformat(),
                               "time_span_hours": 1.5}


def test_the_page_of_a_place(rows):
    page = entity_profile(rows["db"], rows["case"], rows["pune"].id)
    assert page["locations"] == [{"name": "Pune Test", "latitude": 18.5, "longitude": 73.8}]
    assert page["claims"] == [] and page["events"] == [] and len(page["evidence"]) == 1
    assert page["metrics"] == {"degree": 1, "documents": 1, "first_seen": None, "last_seen": None, "time_span_hours": None}


def test_the_evidence_behind_a_finding(rows):
    r = rows
    out = finding_evidence_chain(r["db"], r["case"], r["finding"].id)
    chain = out["evidence_chain"]

    assert list(out) == ["finding", "current_graph_version", "evidence_chain"]
    assert out["finding"]["stale"] is True and chain["complete"] is True
    assert chain["entities"] == [ref(r["mira"]), ref(r["ravi"])]
    assert chain["relationships"] == [{
        "id": r["seen"].id, "relationship_type": "LOCATED_AT", "confidence": 0.7, "source": ref(r["ravi"]),
        "target": ref(r["pune"]), "provenance": {
            "document_id": r["file"].id, "document": "note.txt", "location": {"line": 2}, "snippet": "Ravi in Pune",
            "extraction_method": "rule", "evidence_id": r["paper"].id}}]
    assert [(e["id"], e["document"], len(e["claims"])) for e in chain["evidence"]] == [
        (r["loose"].id, None, 0), (r["paper"].id, "note.txt", 3)]
    # here a place is looked up by its number, so the twin keeps its name
    assert [(c["id"], c["object_entity"], c["location"]) for c in chain["evidence"][1]["claims"]] == [
        (r["was_at"].id, ref(r["pune"]), "Pune Test"), (r["elsewhere"].id, None, "pune test"),
        (r["about_him"].id, ref(r["ravi"]), None)]
    assert chain["missing"] == [f"{what} {GONE} is referenced but no longer exists"
                                for what in ("entity", "relationship", "evidence")]


def test_a_finding_with_nothing_behind_it_says_so(rows):
    chain = finding_evidence_chain(rows["db"], rows["case"], rows["empty"].id)["evidence_chain"]
    assert chain["complete"] is False and chain["entities"] == chain["relationships"] == chain["evidence"] == []
    assert len(chain["missing"]) == 1 and chain["missing"][0].startswith("this finding links no entities")
