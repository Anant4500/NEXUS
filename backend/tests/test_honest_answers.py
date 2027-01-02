"""Five places where the server answered wrongly, changed its answer by chance,
or left something out. Each test failed before the repair.
"""

from __future__ import annotations

import pytest
from sqlalchemy import select

from app.core.database import SessionLocal
from app.core.errors import ApiError
from app.models import (Case, Document, Entity, EntityCandidate, Evidence, EvidenceClaim, GraphFinding, Relationship,
                        RelationshipCandidate)
from app.services.entity_profile import entity_profile
from app.services.graph_intelligence import (EntityRecord, RelationshipRecord, analyze_bridges, analyze_clusters,
                                             build_case_graph)
from app.services.graph_intelligence.endpoints import get_paths
from app.services.investigation_intelligence.finding_service import finding_evidence_chain


@pytest.fixture()
def add():
    """Writes invented rows straight into the database; none of them is kept."""
    with SessionLocal() as db:
        def one(model, **values):
            row = model(**values)
            db.add(row)
            db.flush()
            return row
        one.db = db
        yield one
        db.rollback()


def test_a_document_without_a_stored_file_is_missing_not_an_error(client, investigator):
    """The documents of the demonstration cases are only described."""
    with SessionLocal() as db:
        doc = db.scalars(select(Document).where(Document.storage_path.is_(None))).first()
        address = f"/api/v1/cases/{doc.case_id}/documents/{doc.id}/download"
    answer = client.get(address, headers=investigator)
    assert answer.status_code == 404
    assert answer.json()["error"]["code"] == "DOCUMENT_FILE_MISSING"


def test_the_fingerprint_says_whether_there_is_a_file(client, admin):
    """The web app offers the original file only where there is a fingerprint."""
    seen = set()
    for case in client.get("/api/v1/cases", headers=admin).json():
        for doc in client.get(f"/api/v1/cases/{case['id']}/documents", headers=admin).json()[:5]:
            there = client.get(f"/api/v1/cases/{case['id']}/documents/{doc['id']}/download", headers=admin).status_code == 200
            assert bool(doc["file_hash"]) == there, doc["filename"]
            seen.add(there)
    assert seen == {True, False}


def test_of_two_equal_bridges_the_first_in_the_list_is_named():
    """The order of a set of texts changes from start to start. With twenty
    graphs, choosing by it would hardly ever pass by luck."""
    for n in range(0, 200, 10):
        entities = [EntityRecord(1000 + n + i, 1, "person", f"P{n + i}") for i in range(4)]
        links = [RelationshipRecord(2000 + n + i, 1, a.id, b.id, "CALLED")
                 for i, (a, b) in enumerate(zip(entities, entities[1:]))]
        graph = build_case_graph(entities, links, {}, {})
        bridges = analyze_bridges(graph)
        assert len(bridges) == 2 and bridges[0].bridge_score == bridges[1].bridge_score
        cluster = analyze_clusters(graph, {b.node_id: {"display_name": b.display_name, "bridge_score": b.bridge_score}
                                           for b in bridges})[0]
        assert cluster.key_bridge["display_name"] == bridges[0].display_name


def test_an_entity_of_another_case_is_not_found(add):
    """Items and accepted entities are numbered separately, so a number of
    another case's entity can also be that of an item here."""
    here, there = (add(Case, case_number=f"TEST-HONEST-{i}", title="Invented", is_synthetic=True) for i in (1, 2))
    file = add(Document, case_id=here.id, filename="a.txt", file_type="txt", processing_status="PROCESSED")
    number = 9_100_001
    add(Entity, id=number, case_id=there.id, entity_type="person", canonical_name="Someone There")
    add(EntityCandidate, id=number, case_id=here.id, document_id=file.id, entity_type="person",
        candidate_name="Someone Here", status="PENDING")
    only_item = add(EntityCandidate, id=number + 1, case_id=here.id, document_id=file.id, entity_type="person",
                    candidate_name="Not Accepted", status="PENDING")
    for entity_id, code in ((number, "ENTITY_NOT_FOUND"), (only_item.id, "ENTITY_NOT_CONFIRMED"), (number + 2, "ENTITY_NOT_FOUND")):
        for ask in (lambda: get_paths(add.db, here.id, entity_id, entity_id, 3, 3),
                    lambda: entity_profile(add.db, here, entity_id)):
            with pytest.raises(ApiError) as refused:
                ask()
            assert refused.value.code == code


def test_a_statement_says_whom_it_is_about(add):
    case = add(Case, case_number="TEST-HONEST-3", title="Invented", is_synthetic=True)
    ravi = add(Entity, case_id=case.id, entity_type="person", canonical_name="Ravi Test")
    paper = add(Evidence, case_id=case.id, evidence_type="statement", description="A note")
    add(EvidenceClaim, case_id=case.id, evidence_id=paper.id, subject_entity_id=ravi.id, predicate="was_at", object_value="Pune")
    finding = add(GraphFinding, case_id=case.id, finding_type="CONTRADICTION", title="T", summary="S", analysis_method="m",
                  graph_version="v", supporting_evidence_ids=[paper.id])
    claim = finding_evidence_chain(add.db, case, finding.id)["evidence_chain"]["evidence"][0]["claims"][0]
    assert claim["subject_entity"] == {"id": ravi.id, "entity_type": "person", "canonical_name": "Ravi Test"}


def test_the_address_of_a_finding_passes_the_subject_on(client):
    fields = client.app.openapi()["components"]["schemas"]["ChainClaimRef"]["properties"]
    assert "subject_entity" in fields


def test_an_entity_lists_the_evidence_it_was_accepted_from(add):
    """It said "no evidence" for somebody who was read from two files."""
    case = add(Case, case_number="TEST-HONEST-4", title="Invented", is_synthetic=True)
    ravi, mira = (add(Entity, case_id=case.id, entity_type="person", canonical_name=n) for n in ("Ravi Test", "Mira Test"))
    link = add(Relationship, case_id=case.id, source_entity_id=ravi.id, target_entity_id=mira.id, relationship_type="CALLED")
    items, links = {}, []
    for name in ("one.txt", "two.txt"):
        file = add(Document, case_id=case.id, filename=name, file_type="txt", processing_status="PROCESSED")
        for who in (ravi, mira):
            items[name, who] = add(EntityCandidate, case_id=case.id, document_id=file.id, entity_type="person",
                                   candidate_name=who.canonical_name, status="ACCEPTED", accepted_entity_id=who.id)
            add(Evidence, case_id=case.id, document_id=file.id, evidence_type="extracted_entity", description=who.canonical_name,
                source_reference=f"candidate:{items[name, who].id}")
        said = add(RelationshipCandidate, case_id=case.id, document_id=file.id, source_candidate_id=items[name, ravi].id,
                   target_candidate_id=items[name, mira].id, relationship_type="CALLED", status="ACCEPTED")
        links.append(add(Evidence, case_id=case.id, document_id=file.id, evidence_type="extracted_relationship",
                         description="the link", source_reference=f"candidate:{said.id}"))

    page = entity_profile(add.db, case, ravi.id)
    assert sorted((e["document"], e["evidence_type"], e["description"]) for e in page["evidence"]) == [
        ("one.txt", "extracted_entity", "Ravi Test"), ("one.txt", "extracted_relationship", "the link"),
        ("two.txt", "extracted_entity", "Ravi Test"), ("two.txt", "extracted_relationship", "the link")]
    assert page["metrics"]["documents"] == 2
    assert link.id == page["connections"][0]["relationship_id"]
