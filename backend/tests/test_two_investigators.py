"""What two people met when they worked a whole case together in the browser."""

from __future__ import annotations

import os
from datetime import datetime, timedelta, timezone

import pytest

from app.core.database import SessionLocal
from app.models import AuditLog
from app.services.entity_extraction import DocumentContent, RuleBasedExtractionProvider
from app.services.graph_intelligence.graph_builder import (EntityRecord, RelationshipRecord,
                                                           build_case_graph)
from app.services.graph_intelligence.path_analysis import find_paths
from app.services.investigation_intelligence.data import EventRecord, EvidenceRecord, Stage4Data
from app.services.investigation_intelligence.timeline_engine import analyze_timeline
from app.services.investigation_intelligence.wording import lasting
from test_alerts import join
from test_case_flow import API, Work
from test_reports import FILES, SAMPLES, accept_everything


@pytest.fixture(scope="module")
def shared(client, investigator, investigator_b):
    """The six sample files, uploaded in turns, accepted and analysed."""
    case = client.post(f"{API}/cases", headers=investigator, json={"title": "Worked by two"}).json()
    join(client, investigator, case)
    people = Work(client, investigator, case["id"]), Work(client, investigator_b, case["id"])
    for n, name in enumerate(FILES):
        with open(os.path.join(SAMPLES, name), "rb") as fh:
            people[n % 2].upload(fh.read(), name)
    accept_everything(people[0])
    assert people[1].analyse().status_code == 200
    return people


# ------------------------------------------------ who did what to whom

def ask(work, question, path="ask"):
    r = work.client.post(f"{API}/cases/{work.case}/copilot/{path}", headers=work.headers, json={"question": question})
    assert r.status_code == 200, r.text
    return r.json()


def test_a_link_is_never_told_backwards(shared):
    """The Copilot said that a phone owns a man, and could swap caller and called."""
    work, _ = shared
    true = {(x["source_label"], x["relationship_type"].replace("_", " ").lower(), x["target_label"])
            for x in work.get(f"/cases/{work.case}/relationships")}
    for a, b in (("Vikrant Lokhande", "Sameer Katkar"), ("Sameer Katkar", "Vikrant Lokhande")):
        answer = ask(work, f"How is {a} connected to {b}?")
        said = answer["answer_text"]
        steps = [line.strip("• ") for line in said.splitlines() if line.strip().startswith("•")]
        assert len(steps) >= 2 and all(any(step == " ".join(t) for t in true) for step in steps), said
        assert "owns Sameer" not in said and "owns Vikrant" not in said
        # the Hindi, Marathi and Urdu answers are made from these
        ends = {(x["source_entity_id"], x["relationship_type"], x["target_entity_id"])
                for x in work.get(f"/cases/{work.case}/relationships")}
        assert {(e["from"], e["relationship_type"], e["to"]) for e in answer["data"]["edges"]} <= ends


def test_paths_say_which_way_each_link_points():
    people = [EntityRecord(1, 9, "person", "Asha"), EntityRecord(2, 9, "phone", "98"), EntityRecord(3, 9, "person", "Ravi")]
    links = [RelationshipRecord(1, 9, 1, 2, "OWNS"), RelationshipRecord(2, 9, 3, 2, "OWNS")]
    graph = build_case_graph(people, links, {}, {})
    (path,) = find_paths(graph, "e1", "e3")
    assert path.forward == [True, False]
    assert "Asha owns 98" in path.explanation and "Ravi owns 98" in path.explanation
    assert "98 owns" not in path.explanation


def test_the_network_findings_too(shared):
    work, _ = shared
    found = work.get(f"/cases/{work.case}/graph/findings")["current_findings"]
    texts = [line for f in found if f["finding_type"] == "HIDDEN_CONNECTION" for line in f["explanation"]]
    assert texts and not any("→ OWNS" in t or "owns Sameer Katkar" in t or "owns Vikrant Lokhande" in t for t in texts)
    ids = {e["canonical_name"]: e["id"] for e in work.get(f"/cases/{work.case}/entities")}
    path = work.get(f"/cases/{work.case}/graph/paths?source_entity_id={ids['Vikrant Lokhande']}"
                    f"&target_entity_id={ids['Sameer Katkar']}")["paths"][0]
    owns = [f for f, kind in zip(path["forward"], path["relationship_types"]) if kind == "OWNS"]
    assert owns == [True, False]  # Vikrant owns ..., ... is owned by Sameer


# ------------------------------------------------------- useful findings only

def test_one_row_of_a_call_record_is_not_a_coincidence(shared):
    """Every row says "called at 10:37" and "was at a tower at 10:37". Half of
    all findings were made of that."""
    work, _ = shared
    found = work.get(f"/cases/{work.case}/investigation/findings")["current_findings"]
    texts = [(f["finding_type"], f["title"], f["summary"]) for f in found]
    assert len(texts) == len(set(texts))
    assert not [f for f in found if f["details"].get("timeline_type") in ("EVENT_OVERLAP", "TEMPORAL_PROXIMITY")]
    assert any(f["details"].get("timeline_type") == "TIMELINE_GAP" for f in found)
    assert not any("event 1" in (f["summary"] or "") or "min." in (f["summary"] or "") and "span" in f["summary"] for f in found)


def test_two_files_about_the_same_moment_are_worth_a_look():
    at = datetime(2026, 7, 3, 10, 37)
    case = Stage4Data(case_id=9, entities=[EntityRecord(1, 9, "phone", "98")],
                      evidence=[EvidenceRecord(1, 9, "x", 50, None), EvidenceRecord(2, 9, "x", 50, None),
                                EvidenceRecord(3, 9, "x", 51, None)],
                      events=[EventRecord(1, 9, "call", at, "98 called 97", 1, None, 1),
                              EventRecord(2, 9, "location", at, "98 was at Tower 7", 1, None, 2),
                              EventRecord(3, 9, "extracted", at, "98 was found in a car", 1, None, 3),
                              EventRecord(4, 9, "extracted", at + timedelta(minutes=20), "98 was switched off", 1, None, 3)])
    case.entities_by_id = {e.id: e for e in case.entities}
    found = [(r.timeline_type, r.title, r.summary) for r in analyze_timeline(case)[0]]
    same = [f for f in found if f[0] == "EVENT_OVERLAP"]
    assert [f[1] for f in same] == ["Same moment in two records: 98, 3 Jul 2026, 10:37"] * 2
    assert {f[2] for f in same} == {"98 called 97. At the same time: 98 was found in a car.",
                                    "98 was at Tower 7. At the same time: 98 was found in a car."}
    near = [f for f in found if f[0] == "TEMPORAL_PROXIMITY"]
    assert near[0][1:] == ("20 minutes apart in two records: 98, 3 Jul 2026, 10:37",
                           "98 called 97. 20 minutes later: 98 was switched off.") and len(near) == 2


def test_no_kind_of_timeline_result_crowds_out_the_others():
    start = datetime(2026, 7, 1, 9, 0)
    events = [EventRecord(2 * n + k, 9, "seen", start + timedelta(days=n), f"seen {n} {k}", 1, None, None)
              for n in range(12) for k in (0, 1)]
    case = Stage4Data(case_id=9, entities=[EntityRecord(1, 9, "person", "Ravi")], events=events)
    case.entities_by_id = {e.id: e for e in case.entities}
    kinds = [r.timeline_type for r in analyze_timeline(case)[0]]
    assert kinds.count("EVENT_OVERLAP") == 5 and kinds.count("TIMELINE_GAP") == 5


@pytest.mark.parametrize("minutes, words", [(1, "1 minute"), (90, "90 minutes"), (300, "5 hours"), (57556, "40 days")])
def test_durations_are_told_in_a_fitting_unit(minutes, words):
    assert lasting(minutes) == words


def test_a_dated_event_has_a_readable_name():
    text = "On 2026-07-05 21:15, Vikrant Lokhande was seen at Swargate with one Sameer Katkar near the ticket window.\n"
    found = RuleBasedExtractionProvider().extract(DocumentContent(
        document_id=1, kind="txt", raw_text=text, lines=[(1, text.strip())]), {})
    name = next(e.name for e in found.entities if e.type == "event")
    assert name.startswith("2026-07-05 21:15 — Vikrant Lokhande was seen at Swargate")
    assert name.endswith(" …") and "On ," not in name


# ------------------------------------------------------------------ the bell

def test_uploads_of_two_people_are_two_alerts(shared, client, investigator, investigator_b):
    """They took turns, which gave one alert for every single file."""
    work, _ = shared
    number = work.get(f"/cases/{work.case}")["case_number"]
    for headers in (investigator, investigator_b):
        items = client.get(f"{API}/alerts", headers=headers).json()["items"]
        titles = [a["title"] for a in items if a["case_number"] == number and a["kind"] == "files"]
        assert titles == ["3 files are ready to review"] * 2


def test_the_overview_and_the_review_count_the_same(client, investigator):
    """An item with an open "is this the same person?" was counted twice."""
    work = Work(client, investigator, client.post(f"{API}/cases", headers=investigator, json={"title": "Counting"}).json()["id"])
    work.accept_all(work.upload("On 2026-06-12 18:30, Imran Sheikh was seen at Swargate.\n"))
    work.upload("Imran Sheikh called 9811122233.\n", "b.txt")
    queue = work.get(f"/cases/{work.case}/review/queue")
    waiting = work.get(f"/cases/{work.case}/analysis/status")["pending_review"]
    assert len(queue["potential_duplicates"]) == 1
    assert sum(waiting[k] for k in ("entity_candidates", "entity_matches", "relationship_candidates")) == queue["total_pending"] == 3


def test_an_open_page_is_one_visit(shared):
    """An open case loads itself again and again."""
    work, _ = shared

    def visits():
        with SessionLocal() as db:
            return [a.id for a in db.query(AuditLog).filter(AuditLog.action == "VIEW_CASE", AuditLog.resource_id == str(work.case))]
    with SessionLocal() as db:
        db.query(AuditLog).filter(AuditLog.id.in_(visits())).delete()
        db.commit()
    for _ in range(4):
        work.get(f"/cases/{work.case}")
    assert len(visits()) == 1
    shared[1].get(f"/cases/{work.case}")
    assert len(visits()) == 2  # somebody else
    with SessionLocal() as db:
        for a in db.query(AuditLog).filter(AuditLog.id.in_(visits())):
            a.timestamp = datetime.now(timezone.utc) - timedelta(minutes=61)
        db.commit()
    work.get(f"/cases/{work.case}")
    assert len(visits()) == 3
