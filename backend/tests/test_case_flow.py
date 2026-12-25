"""Working on a case in any order: uploading, reviewing and analysing at the
same time, starting again after an analysis, and rejecting everything.
"""

from __future__ import annotations

import os
import time
from concurrent.futures import ThreadPoolExecutor

import pytest

from app.core.database import SessionLocal
from app.models import Case

API = "/api/v1"
FIR = ("On 2026-06-12 18:30, Imran Sheikh was seen at Swargate.\n"
       "Vehicle MH-12-AB-1234 is registered to Sunita Pawar.\nImran Sheikh called 9811122233.\n")


@pytest.fixture()
def case(client, investigator):
    return client.post(f"{API}/cases", headers=investigator, json={"title": "Case flow"}).json()["id"]


class Work:
    def __init__(self, client, headers, case):
        self.client, self.headers, self.case = client, headers, case

    def get(self, path):
        r = self.client.get(f"{API}{path}", headers=self.headers)
        assert r.status_code == 200, r.text
        return r.json()

    def upload(self, text, name="a.txt"):
        r = self.client.post(f"{API}/cases/{self.case}/documents", headers=self.headers,
                             files={"file": (name, text.encode() if isinstance(text, str) else text)})
        assert r.status_code == 201, r.text
        for _ in range(300):
            d = self.get(f"/documents/{r.json()['id']}/status")
            if d["processing_status"] in ("PROCESSED", "FAILED"):
                break
            time.sleep(0.05)
        time.sleep(0.1)  # the case state follows right after the file
        return self.get(f"/documents/{r.json()['id']}/extraction")

    def decide(self, action, category, ids):
        r = self.client.post(f"{API}/cases/{self.case}/review/bulk", headers=self.headers,
                             json={"category": category, "action": action, "item_ids": ids})
        assert r.status_code == 200 and r.json()["applied"] == len(ids), r.text

    def accept_all(self, found):
        self.decide("confirm", "entity", [e["id"] for e in found["entities"]])
        self.decide("confirm", "relationship", [x["id"] for x in found["relationships"]])

    def analyse(self):
        return self.client.post(f"{API}/cases/{self.case}/analysis/run", headers=self.headers)

    @property
    def state(self):
        return self.get(f"/cases/{self.case}/lifecycle")["workflow_state"]

    @property
    def freshness(self):
        return self.get(f"/cases/{self.case}/analysis/status")["state"]


@pytest.fixture()
def work(client, investigator, case):
    return Work(client, investigator, case)


def test_two_people_with_the_same_name(work):
    """"Not a match" keeps them apart, and is remembered."""
    work.accept_all(work.upload("On 2026-06-12 18:30, Imran Sheikh was seen at Swargate.\n"))
    found = work.upload("Imran Sheikh called 9811122233.\n", "b.txt")
    match = work.get(f"/cases/{work.case}/review/queue")["potential_duplicates"][0]
    at = f"{API}/documents/{found['document']['id']}/extraction/matches/{match['match_id']}/reject"
    r = work.client.post(at, headers=work.headers)
    assert r.status_code == 200 and r.json()["status"] == "REJECTED", r.text
    assert work.client.post(at, headers=work.headers).status_code == 409
    assert work.get(f"/cases/{work.case}/review/queue")["potential_duplicates"] == []
    work.decide("confirm", "entity", [e["id"] for e in found["entities"]])
    names = [e["canonical_name"] for e in work.get(f"/cases/{work.case}/entities")]
    assert [n for n in names if n.startswith("Imran")] == ["Imran Sheikh", "Imran Sheikh (B)"]


def test_a_dismissed_hypothesis_no_longer_counts(work):
    work.accept_all(work.upload(FIR))
    at = f"{API}/cases/{work.case}/investigation/hypotheses"
    one = work.client.post(at, headers=work.headers, json={"title": "He was somewhere else"}).json()
    assert work.get(f"/cases/{work.case}")["counts"]["hypotheses"] == 1
    r = work.client.post(f"{at}/{one['id']}/dismiss", headers=work.headers, json={"note": "He was in hospital"})
    assert r.status_code == 200 and (r.json()["status"], r.json()["review_note"]) == ("DISMISSED", "He was in hospital")
    assert work.get(f"/cases/{work.case}")["counts"]["hypotheses"] == 0
    assert work.client.post(f"{at}/{one['id']}/dismiss", headers=work.headers, json={}).status_code == 409


def test_two_people_start_the_analysis_at_the_same_moment(work, monkeypatch):
    """Both looked for earlier results, found none, and stored everything twice."""
    from app.services.graph_intelligence import finding_service as network
    from app.services.investigation_intelligence import finding_service as results

    def slowly(module, name):  # so that they are sure to meet
        real = getattr(module, name)
        monkeypatch.setattr(module, name, lambda *a, **k: (time.sleep(0.4), real(*a, **k))[1])
    slowly(results, "detect_contradictions")
    slowly(network, "_all_findings")
    from test_reports import FILES, SAMPLES, accept_everything
    for name in FILES[2:]:
        with open(os.path.join(SAMPLES, name), "rb") as fh:
            work.upload(fh.read(), name)
    accept_everything(work)
    ways = ("analysis/run", "analysis/run", "investigation/analyze", "graph/analyze")
    with ThreadPoolExecutor(len(ways)) as pool:
        answers = list(pool.map(lambda way: work.client.post(f"{API}/cases/{work.case}/{way}", headers=work.headers), ways))
    assert [r.status_code for r in answers] == [200] * 4, [r.text[:300] for r in answers]
    for found in (work.get(f"/cases/{work.case}/investigation/findings"), work.get(f"/cases/{work.case}/graph/findings")):
        titles = [(f["finding_type"], f["title"], f["summary"]) for f in found["current_findings"]]
        assert titles and len(titles) == len(set(titles))
    with SessionLocal() as db:
        from app.models import CaseAnalysisRun
        runs = db.query(CaseAnalysisRun).filter(CaseAnalysisRun.case_id == work.case).all()
    assert sorted(r.version for r in runs) == [1, 2, 3]
    assert sorted(r.status for r in runs) == ["COMPLETED", "NO_CHANGES", "NO_CHANGES"]
    assert work.freshness == "up-to-date"


def test_analysis_while_items_still_wait_for_review(work):
    found = work.upload(FIR)
    rest = work.upload("Kavita Rane was seen at Katraj.\n", "b.txt")
    work.accept_all(found)
    assert work.state == "REVIEW_REQUIRED"
    r = work.analyse()
    assert r.status_code == 200 and r.json()["status"] == "completed", r.text
    # analysed, and the open items are still open
    assert (work.freshness, work.state) == ("up-to-date", "REVIEW_REQUIRED")
    work.accept_all(rest)
    assert (work.freshness, work.state) == ("stale", "READY_FOR_ANALYSIS")
    assert work.analyse().json()["status"] == "completed"
    assert (work.freshness, work.state) == ("up-to-date", "ANALYSIS_COMPLETE")


def test_new_files_after_the_analysis(work):
    work.accept_all(work.upload(FIR))
    work.analyse()
    assert work.state == "ANALYSIS_COMPLETE"
    more = work.upload("Imran Sheikh called 9000011111.\n", "b.txt")
    assert more["document"]["processing_status"] == "PROCESSED"
    assert work.state == "REVIEW_REQUIRED"


def test_only_rejecting_after_an_analysis_leaves_it_complete(work):
    work.accept_all(work.upload(FIR))
    work.analyse()
    more = work.upload("Kavita Rane was seen at Katraj.\n", "b.txt")
    work.decide("reject", "entity", [e["id"] for e in more["entities"]])
    assert (work.freshness, work.state) == ("up-to-date", "ANALYSIS_COMPLETE")


def test_everything_rejected_starts_over(work):
    found = work.upload(FIR)
    work.decide("reject", "entity", [e["id"] for e in found["entities"]])
    assert work.state == "DRAFT"
    assert work.get(f"/cases/{work.case}/review/queue")["total_pending"] == 0
    r = work.analyse()
    assert r.status_code == 200 and r.json()["status"] == "insufficient"
    work.accept_all(work.upload("Imran Sheikh called 9000011111.\n", "b.txt"))
    assert work.state == "READY_FOR_ANALYSIS"


def test_items_set_aside_do_not_hold_the_case(work, client, investigator):
    found = work.upload(FIR)
    later = next(e for e in found["entities"] if e["entity_type"] == "event")
    r = client.post(f"{API}/documents/{found['document']['id']}/extraction/candidates/{later['id']}/defer",
                    headers=investigator)
    assert r.status_code == 200
    found["entities"].remove(later)
    work.accept_all(found)
    assert work.state == "READY_FOR_ANALYSIS"


def test_rejecting_an_item_closes_its_match_question(work):
    work.accept_all(work.upload(FIR))
    second = work.upload("Imran Sheikh met Kavita Rane.\n", "b.txt")
    asked = next(e for e in second["entities"] if e["candidate_name"] == "Imran Sheikh")
    assert asked["match"]["status"] == "PENDING"
    work.decide("reject", "entity", [e["id"] for e in second["entities"]])
    queue = work.get(f"/cases/{work.case}/review/queue")
    assert queue["total_pending"] == 0 and work.state == "READY_FOR_ANALYSIS"


def test_two_people_with_the_same_name_stay_two(work):
    work.accept_all(work.upload("Name,Mobile\nRamesh Kumar,9822044117\n", "a.csv"))
    second = work.upload("Name,Mobile\nRamesh Kumar,8811122233\n", "b.csv")
    asked = next(e for e in second["entities"] if e["entity_type"] == "person")
    work.decide("reject", "match", [asked["match"]["id"]])      # "not a match"
    work.accept_all(second)
    links = {(r["source_label"], r["target_label"]) for r in work.get(f"/cases/{work.case}/relationships")}
    assert links == {("Ramesh Kumar", "9822044117"), ("Ramesh Kumar (B)", "8811122233")}
    # a third file can belong to either of them
    third = work.upload("Name,Mobile\nRamesh Kumar,7011122244\n", "c.csv")
    assert {m["existing_entity_name"] for m in third["matches"]} == {"Ramesh Kumar", "Ramesh Kumar (B)"}


def test_the_same_tower_in_two_files_is_not_a_question(work):
    text = "Mobile,Tower ID,Date\n{},404-90-1-5,10/06/2026 10:00\n"
    work.accept_all(work.upload(text.format("9822044117"), "a.csv"))
    assert work.upload(text.format("8811122233"), "b.csv")["matches"] == []


def test_the_intelligence_tab_records_its_analysis_too(work, client, investigator):
    work.accept_all(work.upload(FIR))
    r = client.post(f"{API}/cases/{work.case}/investigation/analyze", headers=investigator)
    assert r.status_code == 200, r.text
    assert (work.freshness, work.state) == ("up-to-date", "ANALYSIS_COMPLETE")


def test_an_analysis_without_findings_still_counts(work):
    work.accept_all(work.upload("Name,Mobile\nRamesh Kumar,9822044117\n", "a.csv"))
    work.analyse()
    assert work.get(f"/cases/{work.case}/investigation/status")["state"] == "up-to-date"


def test_demo_cases_can_be_analysed(client, investigator):
    with SessionLocal() as db:
        demo = [c.id for c in db.query(Case).filter(Case.is_synthetic)]
    assert demo
    for case_id in demo:
        r = client.post(f"{API}/cases/{case_id}/analysis/run", headers=investigator)
        assert r.status_code == 200, (case_id, r.text)
        assert r.json()["status"] in ("completed", "no_changes", "insufficient")
        # running it again says so, also where the first run found nothing
        again = client.post(f"{API}/cases/{case_id}/analysis/run", headers=investigator)
        assert again.json()["status"] in ("no_changes", "insufficient"), again.text[:300]


def test_a_closed_case_takes_nothing_more(work, client, investigator):
    work.accept_all(work.upload(FIR))
    assert client.post(f"{API}/cases/{work.case}/close", headers=investigator).status_code == 200
    r = client.post(f"{API}/cases/{work.case}/documents", headers=investigator, files={"file": ("b.txt", b"x y")})
    assert r.status_code == 409 and r.json()["error"]["code"] == "CASE_CLOSED"
    assert work.analyse().json()["error"]["code"] == "CASE_CLOSED"


# =================================================== what the upload lets through

@pytest.mark.parametrize("text", [
    "Name;Mobile\nRamesh Kumar;9822044117\n", "Name\tMobile\nRamesh Kumar\t9822044117\n", "9822044117\n8811122233\n",
    "\nName,Mobile\nRamesh Kumar,9822044117\n"], ids=["semicolons", "tabs", "numbers only", "empty first line"])
def test_every_kind_of_csv_gets_past_the_upload(work, text):
    found = work.upload(text, "list.csv")
    assert "9822044117" in {e["candidate_name"] for e in found["entities"]}


# ========================================================== names in running text

def test_people_and_places_in_a_report(work):
    found = work.upload("FIRST INFORMATION REPORT. Police Station Swargate.\n"
                        "Complainant Zubin Pestonji s/o Rustom Pestonji, aged 45, stated that the accused "
                        "RAMESH KUMAR YADAV fled.\nOn 2026-06-12 18:30, Imran Sheikh was seen at Katraj.\n"
                        "Sai Traders paid by cheque. The Indian Penal Code applies.\n")
    names = {(e["entity_type"], e["candidate_name"]) for e in found["entities"] if e["entity_type"] in ("person", "location")}
    assert names == {("person", "Zubin Pestonji"), ("person", "Rustom Pestonji"), ("person", "Ramesh Kumar Yadav"),
                     ("person", "Imran Sheikh"), ("location", "Katraj")}
    assert ("Imran Sheikh", "LOCATED_AT", "Katraj") in {
        (r["source_name"], r["relationship_type"], r["target_name"]) for r in found["relationships"]}


def test_every_sentence_keeps_its_own_date():
    from app.services.entity_extraction import DocumentContent, RuleBasedExtractionProvider

    page = ("On 2026-06-12 18:30, Imran Sheikh was seen at Swargate. He met\nMr. R. K. Sharma there.\n\n"
            "On 2026-06-14 09:15, Imran Sheikh was seen at Katraj.")
    r = RuleBasedExtractionProvider().extract(
        DocumentContent(document_id=1, kind="pdf", raw_text=page, pages=[{"page": 1, "text": page}]), {})
    assert [(c.location_name, c.event_time) for c in r.claims] == [
        ("Swargate", "2026-06-12 18:30"), ("Katraj", "2026-06-14 09:15")]
    assert len([e for e in r.entities if e.type == "event"]) == 2


@pytest.mark.parametrize("lang, text, names", [
    ("hi", "आरोपी सुनील देशमुख ने बताया कि सुनीता पवार पुणे गई थी। पुलिस ने कल रात बाजार में छापा मारा।",
     {"Sunil Deshmukh", "Sunita Pawar"}),
    ("mr", "काल सुनील देशमुख आणि नागेश पवार कुर्ला येथे भेटले. पोलिसांनी रात्री बाजारात छापा टाकला.",
     {"Sunil Deshmukh", "Nagesh Pawar"}),
    ("ur", "سنیتا پوار اور سلیم خان ملے۔ پولیس نے کل رات بازار میں چھاپہ مارا۔", {"Sunita Pawar", "Salim Khan"})])
def test_names_in_hindi_marathi_and_urdu(lang, text, names):
    from app.services.language.detect import NAME_STOPWORDS
    from app.services.person_names import find_script

    assert {f.name for f, _ in find_script(text, lang, NAME_STOPWORDS[lang])} == names


def test_an_address_belongs_to_the_person_and_not_to_the_relative(work):
    found = work.upload("Witness Farida Bagwan w/o Yusuf Bagwan, aged 38, r/o Model Colony, met Sameer Katkar.\n"
                        "On 2026-07-09 07:30, Sameer Katkar was seen at Katraj.\nAnand Stationers paid him.\n")
    assert {(r["source_name"], r["target_name"]) for r in found["relationships"]} == {
        ("Farida Bagwan", "Model Colony"), ("Sameer Katkar", "Katraj")}
    assert "Anand Stationers" not in {e["candidate_name"] for e in found["entities"] if e["entity_type"] == "person"}
