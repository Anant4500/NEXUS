"""PDF reports: what is in them, where it comes from, and who may have them.

All names and numbers are made up.
"""

from __future__ import annotations

import hashlib
import os
from concurrent.futures import ThreadPoolExecutor

import pymupdf
import pytest

from app.core.database import SessionLocal
from app.core.storage import get_storage
from app.models import AuditLog, Case, CaseReport, Evidence, GraphFinding
from app.services import case_report
from app.services.case_report import layout, picture
from app.services.graph_intelligence.finding_service import load_evidence_index
from test_case_flow import API, Work

SAMPLES = os.path.join(os.path.dirname(__file__), "..", "..", "docs", "demo", "samples", "patterns")
FILES = ("1_call_record_9000022201.csv", "2_call_record_9000022202.csv", "3_phone_owners.csv",
         "4_bank_transfers.csv", "5_bank_statement.csv", "6_statement.txt")


class Reports:
    def __init__(self, client, headers, case):
        self.client, self.headers, self.case = client, headers, case

    def make(self, headers=None):
        return self.client.post(f"{API}/cases/{self.case}/reports", headers=headers or self.headers)

    def list(self, headers=None):
        return self.client.get(f"{API}/cases/{self.case}/reports", headers=headers or self.headers)

    def download(self, report_id, headers=None, case=None):
        return self.client.get(f"{API}/cases/{case or self.case}/reports/{report_id}/download",
                               headers=headers or self.headers)


def words(data: bytes) -> str:
    """The text of a PDF on one line."""
    flags = pymupdf.TEXTFLAGS_TEXT & ~pymupdf.TEXT_PRESERVE_LIGATURES  # "fi" as two letters
    with pymupdf.open(stream=data) as doc:
        return " ".join(" ".join(page.get_text(flags=flags) for page in doc).split())


def closed_up(text: str) -> str:
    """Without spaces and line ends: long words are broken into several lines."""
    return "".join(text.replace("\u200b", "").split())


def accept_everything(work: Work) -> None:
    for _ in range(2):
        for category, key, field in (("match", "potential_duplicates", "match_id"), ("entity", "new_entities", "id"),
                                     ("relationship", "candidate_relationships", "id")):
            ids = [x[field] for x in work.get(f"/cases/{work.case}/review/queue")[key]]
            if ids:
                work.decide("confirm", category, ids)


def new_case(client, headers, title="Report check", **more) -> int:
    return client.post(f"{API}/cases", headers=headers, json={"title": title, **more}).json()["id"]


@pytest.fixture(scope="module")
def pattern_case(client, investigator):
    """The six sample files, accepted and analysed. One more file is not reviewed."""
    work = Work(client, investigator, new_case(client, investigator, "Swargate cash and phones"))
    for name in FILES:
        with open(os.path.join(SAMPLES, name), "rb") as fh:
            found = work.upload(fh.read(), name)
        assert found["document"]["processing_status"] == "PROCESSED"
        accept_everything(work)
    work.upload("Pestonji Unreviewed was seen at Deccan.\n", "7_new.txt")
    assert work.analyse().json()["status"] == "completed"
    return work


@pytest.fixture(scope="module")
def reports(client, investigator, pattern_case):
    return Reports(client, investigator, pattern_case.case)


@pytest.fixture(scope="module")
def pdf(reports):
    made = reports.make()
    assert made.status_code == 201, made.text
    return reports.download(made.json()["id"]).content


# ---------------------------------------------------------------- the contents

def test_the_report_has_all_chapters(pdf):
    text = words(pdf)
    for title in ("Team", "Files", "People and organisations", "Phones, accounts and vehicles",
                  "Who and what is connected", "Calls", "Money", "Suspicious patterns", "Contradictions", "Timeline",
                  "How people are connected", "Open questions", "How this report was made"):
        assert text.count(title) >= 2, title  # in the contents and as a heading
    with pymupdf.open(stream=pdf) as doc:
        assert [t for level, t, _ in doc.get_toc() if level == 1][0] == "1  Team"
        for page in doc:  # the list of contents leads to the right page
            for link in page.get_links():
                assert 0 < link["page"] < len(doc)
        assert doc.metadata["title"].endswith("Swargate cash and phones")


def test_every_pattern_names_its_rows(pdf):
    text = words(pdf)
    for found, source in (("Payments just under 50,000: 50100700000001 (Vikrant Lokhande)", "Source: F5 rows 3-9"),
                          ("Money returns to 50100700000001 (Vikrant Lokhande)", "Source: F4 rows 2-4"),
                          ("Possible throwaway phone: 9000022201 (Vikrant Lokhande)", "Source: F1 rows 3-14"),
                          ("Repeatedly at the same places: 9000022201", "Source: F1 rows 3-14; F2 rows 3-70")):
        chapter = text[text.rindex("Suspicious patterns"):]
        assert source in chapter[chapter.index(found):][:1100], found
    # "also has" lists other phones, not the bank account of the same person
    assert "The same person also has 9000022203." in text


def test_people_are_connected_through_their_phones_and_accounts(pdf):
    text = words(pdf)
    chapter = text[text.rindex("People in contact"):]
    assert "Vikrant Lokhande Sameer Katkar 3 calls F1 rows 4, 8, 12" in chapter
    assert "2,40,000 from Vikrant Lokhande to Meghdoot Traders F4 row 2" in chapter


def test_statements_and_payments_are_in_the_timeline(pdf):
    text = words(pdf)
    assert "5 Jul 2026, 21:15 On 2026-07-05 21:15, Vikrant Lokhande was seen at Swargate" in text
    assert "4 Jul 2026 48,500 in cash paid into 50100700000001 (Vikrant Lokhande) F5" in text


def test_unreviewed_items_are_counted_but_not_printed(pdf):
    text = words(pdf)
    assert "not reviewed yet and not in this report (from F7)" in text
    assert "Pestonji" not in text and "7_new.txt" in text


def test_files_come_with_their_fingerprint(pdf):
    with open(os.path.join(SAMPLES, FILES[0]), "rb") as fh:
        fingerprint = hashlib.sha256(fh.read()).hexdigest()
    assert fingerprint in closed_up(words(pdf))


def test_nothing_runs_off_the_page(client, investigator, pdf):
    made = [pdf]
    with SessionLocal() as db:
        demo = [c.id for c in db.query(Case).filter(Case.is_synthetic)]
    for case_id in demo:
        r = Reports(client, investigator, case_id)
        client.post(f"{API}/cases/{case_id}/analysis/run", headers=investigator)
        report = r.make()
        assert report.status_code == 201, (case_id, report.text)
        made.append(r.download(report.json()["id"]).content)
        assert "Made-up demonstration data" in words(made[-1])
    for data in made:
        with pymupdf.open(stream=data) as doc:
            for page in doc:
                for x0, y0, x1, y1, word, *_ in page.get_text("words"):
                    assert layout.LEFT - 1 <= x0 and x1 <= layout.RIGHT + 1.5 and y1 < layout.PAGE.height - 20, word


def test_contradictions_are_told_without_internal_numbers(client, investigator):
    with SessionLocal() as db:
        case_id = db.query(Case).filter(Case.case_number == "CASE-DEMO-CONTRA-01").one().id
    client.post(f"{API}/cases/{case_id}/analysis/run", headers=investigator)
    r = Reports(client, investigator, case_id)
    text = words(r.download(r.make().json()["id"]).content)
    assert ("The files place Aarav Deshmukh at Pune Central Station (demo) and at CSMT Mumbai (demo) within 20 minutes. "
            "The places are 119 km apart. At 100 km/h the way takes at least 71 minutes.") in text
    assert "Event 3" not in text and "Evidence 4" not in text and "T09:00:00" not in text


# ------------------------------------------------------ when things have changed

def test_results_of_an_old_analysis_are_left_out(client, investigator):
    work = Work(client, investigator, new_case(client, investigator))
    r = Reports(client, investigator, work.case)
    assert "too little accepted data for an analysis" in words(r.download(r.make().json()["id"]).content)
    work.accept_all(work.upload("Name,Mobile\nRamesh Kumar,9822044117\n", "a.csv"))
    assert "The analysis has not been run." in words(r.download(r.make().json()["id"]).content)
    work.analyse()
    assert "has not been run" not in words(r.download(r.make().json()["id"]).content)
    work.accept_all(work.upload("Name,Mobile\nSuresh Patil,9822044118\n", "b.csv"))
    text = words(r.download(r.make().json()["id"]).content)
    assert "The analysis is out of date." in text and "The analysis found none" not in text


def test_a_dismissed_result_is_not_printed(client, investigator, reports):
    with SessionLocal() as db:
        finding = db.query(GraphFinding).filter(GraphFinding.case_id == reports.case, GraphFinding.title.like(
            "Unusually many calls%")).order_by(GraphFinding.id.desc()).first()
        finding.status, finding_id = "DISMISSED", finding.id
        db.commit()
    text = words(reports.download(reports.make().json()["id"]).content)
    assert "Unusually many calls" not in text
    assert "1 result of the analysis the team dismissed is left out." in text
    with SessionLocal() as db:
        db.get(GraphFinding, finding_id).status = "ACTIVE"
        db.commit()


def test_a_report_stays_as_it_was_made(client, investigator):
    work = Work(client, investigator, new_case(client, investigator))
    work.accept_all(work.upload("Name,Mobile\nRamesh Kumar,9822044117\n", "a.csv"))
    r = Reports(client, investigator, work.case)
    first = r.make().json()
    before = r.download(first["id"]).content
    work.accept_all(work.upload("Name,Mobile\nSuresh Patil,9822044118\n", "b.csv"))
    second = r.make().json()
    assert (first["number"], second["number"]) == (1, 2)
    assert first["graph_version"] != second["graph_version"]
    assert r.download(first["id"]).content == before
    assert hashlib.sha256(before).hexdigest() == first["sha256"] and len(before) == first["file_size"]
    assert [x["number"] for x in r.list().json()] == [2, 1]


# ------------------------------------------------------------------ who and when

def test_it_is_recorded_who_made_and_downloaded_a_report(client, investigator, reports):
    made = reports.make().json()
    assert made["created_by_name"] == "Test Investigator"
    r = reports.download(made["id"])
    assert r.headers["content-type"] == "application/pdf"
    assert f"_report_{made['number']}.pdf" in r.headers["content-disposition"]
    with SessionLocal() as db:
        done = db.query(AuditLog).filter(AuditLog.resource_type == "case_report",
                                         AuditLog.resource_id == str(made["id"])).order_by(AuditLog.id).all()
    assert [a.action for a in done] == ["REPORT_CREATED", "REPORT_DOWNLOADED"]
    assert done[0].meta["sha256"] == made["sha256"] and done[0].meta["case_id"] == reports.case


def test_outsiders_do_not_learn_that_there_is_a_report(reports, investigator_b, analyst, pdf):
    report_id = reports.list().json()[0]["id"]
    for headers in (investigator_b, analyst):
        assert reports.list(headers).status_code == 404
        assert reports.make(headers).status_code == 404 if headers is investigator_b else 403
        assert reports.download(report_id, headers).status_code == 404


def test_analysts_read_but_do_not_make_reports(client, investigator, analyst):
    with SessionLocal() as db:
        demo = db.query(Case).filter(Case.is_synthetic).order_by(Case.id).first().id
    r = Reports(client, investigator, demo)
    made = r.make().json()
    assert r.download(made["id"], analyst).status_code == 200
    assert r.make(analyst).status_code == 403


def test_a_report_is_not_reachable_through_another_case(client, investigator, reports, pdf):
    other = new_case(client, investigator)
    assert reports.download(reports.list().json()[0]["id"], case=other).status_code == 404


def test_a_changed_file_is_not_handed_out(client, investigator):
    r = Reports(client, investigator, new_case(client, investigator))
    made = r.make().json()
    with SessionLocal() as db:
        key = db.get(CaseReport, made["id"]).storage_path
    get_storage().save(key, get_storage().open(key).getvalue() + b" ")
    answer = r.download(made["id"])
    assert answer.status_code == 409 and answer.json()["error"]["code"] == "REPORT_CHANGED"


def test_two_people_at_the_same_moment_get_two_numbers(client, investigator):
    r = Reports(client, investigator, new_case(client, investigator))
    with ThreadPoolExecutor(4) as pool:
        made = [x.json() for x in pool.map(lambda _: r.make(), range(4))]
    assert sorted(m["number"] for m in made) == [1, 2, 3, 4]
    assert all(r.download(m["id"]).status_code == 200 for m in made)


def test_a_failure_leaves_no_half_report(client, investigator, monkeypatch):
    r = Reports(client, investigator, new_case(client, investigator))

    def broken(*_):
        raise RuntimeError("no paper")
    monkeypatch.setattr(case_report, "render", broken)
    answer = r.make()
    assert answer.status_code == 500 and "no paper" not in answer.text
    monkeypatch.undo()
    assert r.list().json() == []
    assert r.make().json()["number"] == 1


# -------------------------------------------------------------- awkward contents

def test_text_from_a_case_is_printed_and_not_carried_out(client, investigator):
    title = '<img src="file:///C:/Windows/win.ini"> <b>bold</b> & Co'
    case = new_case(client, investigator, title, description="<script>1</script> " + "A long story. " * 700)
    work = Work(client, investigator, case)
    work.accept_all(work.upload('Name,Mobile\n"<b>Ramesh</b> & Söhne",9822044117\n', "w" * 180 + ".csv"))
    r = Reports(client, investigator, case)
    data = r.download(r.make().json()["id"]).content
    text = words(data)
    assert closed_up(title) in closed_up(text)
    assert "<b>Ramesh</b> & Söhne" in text and "<script>1</script> A long story." in text
    assert "w" * 180 in closed_up(text)
    with pymupdf.open(stream=data) as doc:
        assert not any(page.get_images() for page in doc)


def test_hindi_marathi_and_urdu_are_drawn_with_their_own_letters(client, investigator):
    work = Work(client, investigator, new_case(client, investigator, "पुणे प्रकरण"))
    work.upload("On 2026-06-12 18:30 राजेश कुमार पुणे में देखा गया।\n", "hindi.txt")
    work.upload("2026-06-12 18:30 کو راجیش کمار پونے میں دیکھا گیا۔\n", "urdu.txt")
    accept_everything(work)
    r = Reports(client, investigator, work.case)
    with pymupdf.open(stream=r.download(r.make().json()["id"]).content) as doc:
        fonts = {f[3] for page in doc for f in page.get_fonts()}
    assert any("Devanagari" in f for f in fonts) and any("Naskh Arabic" in f for f in fonts)


def test_long_tables_repeat_their_heading_and_keep_rows_whole():
    sheet = layout.Sheet("left", "right", "foot")
    sheet.heading("1  Long")
    sheet.table([("Number", 1, ""), ("Text", 3, "")], [[f"row{n}", "two lines " * 14 + f"end{n}"] for n in range(120)])
    data, pages = sheet.finish("t", "a")
    with pymupdf.open(stream=data) as doc:
        assert pages == len(doc) > 3
        for number, page in enumerate(doc):
            text = page.get_text()
            assert "Number" in text and f"Page {number + 1} of {pages}" in text
            assert text.count("row") == text.count("end")  # no row is cut in two


def test_a_dense_network_shows_its_strongest_lines():
    """Everybody pays everybody: that must not become a ball of lines."""
    class Link:
        def __init__(self, a, b):
            self.source, self.target, self.type, self.count = a, b, "TRANSFERRED_TO", a + b

    class Thing:
        entity_type = "account"

    class Dense:
        findings, entities = [], {i: Thing() for i in range(1, 41)}

        class records:
            links = [Link(a, b) for a in range(1, 41) for b in range(1, a)]

    shown, lines, left_out = picture.choose(Dense)
    assert len(shown) == picture.MOST and len(lines) == picture.MOST_LINES
    assert left_out == 32 * 31 // 2 - picture.MOST_LINES
    assert {i for pair in lines for i in pair} == set(shown)  # nobody hangs in the air


def test_names_in_the_picture_do_not_cover_each_other():
    items = list(range(32))
    lines = {(0, n): {} for n in range(1, 20)} | {(n, n + 1): {} for n in range(19, 31)}
    sizes = {i: (90.0, 27.0) for i in items}
    place = picture.arrange(items, lines, sizes, layout.WIDTH, 480)
    assert place == picture.arrange(items, lines, sizes, layout.WIDTH, 480)
    for a in items:
        x, y = place[a]
        assert 45 <= x <= layout.WIDTH - 45 and 13 <= y <= 467
        for b in items[:a]:
            assert abs(x - place[b][0]) > 88 or abs(y - place[b][1]) > 25, (a, b)


# -------------------------------------------------------------- evidence of links

def test_evidence_of_items_and_links_is_not_mixed_up(client, investigator):
    """Items and links are numbered separately, so the same number occurs twice."""
    work = Work(client, investigator, new_case(client, investigator))
    text = "Name,Mobile\nRamesh Kumar,9822044117\nSuresh Patil,9822044118\n"
    for name, content in (("a.csv", text), ("b.csv", "Name,Mobile\nRamesh Kumar,9822044117\n")):
        work.upload(content, name)
        accept_everything(work)
    with SessionLocal() as db:
        kinds = {e.id: e.evidence_type for e in db.query(Evidence).filter(Evidence.case_id == work.case)}
        index = load_evidence_index(db, [work.case])
    links = {k: v for k, v in index.items() if k.startswith("relationship:")}
    assert all(kinds[i] == "extracted_relationship" for ids in links.values() for i in ids)
    assert all(kinds[i] != "extracted_relationship" for k, ids in index.items() if k not in links for i in ids)
    # Ramesh Kumar's phone is stated by both files, the other one by one file
    assert sorted(len(ids) for ids in links.values()) == [1, 2]
