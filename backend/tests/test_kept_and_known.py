"""Marks that survive a new analysis, questions in Hindi, Marathi and Urdu, a
person's own timeline, bank lines without the other side, and known people in
other scripts.

All names and numbers are made up.
"""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from app.services import person_names
from app.services.copilot.intents import CopilotQuestionParser
from app.services.entity_extraction import DocumentContent, RuleBasedExtractionProvider, split_sentences

from test_evidence_tables import accept_everything, read, upload

API = "/api/v1"
ACC = "50100800000002"


@pytest.fixture
def case(client, investigator):
    return client.post(f"{API}/cases", headers=investigator, json={"title": "Kept and known"}).json()["id"]


def add(client, headers, case, name: str, text: str) -> int:
    doc = upload(client, headers, case, name, text)
    for match in client.get(f"{API}/cases/{case}/review/queue", headers=headers).json()["potential_duplicates"]:
        assert client.post(f"{API}/documents/{doc}/extraction/matches/{match['match_id']}/accept", headers=headers, json={}).status_code == 200
    accept_everything(client, headers, case, doc)
    return doc


def analyse(client, headers, case) -> dict:
    assert client.post(f"{API}/cases/{case}/analysis/run", headers=headers, json={}).status_code == 200
    out = {}
    for part in ("investigation", "graph"):
        for f in client.get(f"{API}/cases/{case}/{part}/findings", headers=headers).json()["current_findings"]:
            out[part, f["finding_type"], f["title"]] = f
    return out


# ================================================================ marks

CIRCLE = "Date,From Account,To Account,Amount (INR),Mode\n01/07/2026,501008001,501008002,200000,NEFT\n03/07/2026,501008002,501008003,190000,NEFT\n05/07/2026,501008003,501008001,180000,NEFT\n"


def test_marks_stay_when_the_same_is_found_again(client, investigator, case):
    add(client, investigator, case, "bank.csv", CIRCLE)
    first = analyse(client, investigator, case)
    circle = next(k for k in first if "Money returns" in k[2])
    hub = next(k for k in first if k[0] == "graph" and k[1] == "NETWORK_CLUSTER")
    for key, action in ((circle, "review"), (hub, "dismiss")):
        r = client.post(f"{API}/cases/{case}/{key[0]}/findings/{first[key]['id']}/{action}", headers=investigator, json={"note": "Asked the bank"})
        assert r.status_code == 200, r.text

    add(client, investigator, case, "owner.csv", "Name,Mobile No\nRamesh Kumar,9822044117\n")  # has nothing to do with either
    second = analyse(client, investigator, case)
    assert second[circle]["id"] != first[circle]["id"]
    assert (second[circle]["status"], second[circle]["review_note"]) == ("REVIEWED", "Asked the bank") and second[circle]["reviewed_by_name"]
    assert second[hub]["status"] == "DISMISSED"
    assert all(f["status"] == "ACTIVE" for k, f in second.items() if k not in (circle, hub))


def test_a_result_that_changed_is_open_again(client, investigator, case):
    add(client, investigator, case, "bank.csv", CIRCLE)
    upi = "09/07/2026,UPI/DR/1/SAI/sai@okhdfc,1000,\n"
    add(client, investigator, case, "cash.csv", f"Statement of Account No {ACC},,,\nDate,Narration,Debit,Credit\n{upi}"
        + "".join(f"{d}/07/2026,BY CASH DEPOSIT,,49000\n" for d in range(10, 15)))
    first = analyse(client, investigator, case)
    split = next(k for k in first if "just under" in k[2])
    assert client.post(f"{API}/cases/{case}/investigation/findings/{first[split]['id']}/dismiss", headers=investigator, json={}).status_code == 200
    add(client, investigator, case, "more.csv", f"Statement of Account No {ACC},,,\nDate,Narration,Debit,Credit\n{upi}20/07/2026,BY CASH DEPOSIT,,48000\n")
    assert analyse(client, investigator, case)[split]["status"] == "ACTIVE"  # 6 payments now, not 5


# ============================================================ questions

PEOPLE = ("Nikhil Bhandari", "Aslam Mulani", "Tejas Waghmare")


def ask(text: str):
    entities = [SimpleNamespace(id=i, canonical_name=n, entity_type="person") for i, n in enumerate(PEOPLE)]
    return CopilotQuestionParser(SimpleNamespace(data=SimpleNamespace(entities=entities, entity_metadata={}))).parse(text)


@pytest.mark.parametrize("intent, questions", {
    "relationship_path": ["निखिल भंडारी और असलम मुलानी का संबंध क्या है?", "निखिल भंडारी आणि असलम मुलानी यांचा संबंध काय आहे?",
                          "निखिल भंडारी असलम मुलानी से कैसे जुड़ा है?", "Nikhil Bhandari اور Aslam Mulani کا تعلق کیا ہے؟"],
    "neighbourhood": ["निखिल भंडारी से कौन जुड़ा है?", "निखिल भंडारीशी कोणाचा संबंध आहे?", "Nikhil Bhandari سے کس کا رابطہ ہے؟"],
    "timeline": ["निखिल भंडारी के साथ क्या हुआ?", "निखिल भंडारी सोबत काय घडले?", "Nikhil Bhandari کے ساتھ کیا ہوا؟", "यह कब हुआ?"],
    "contradictions": ["क्या विरोधाभास हैं?", "कोणत्या विसंगती आहेत?", "کیا تضاد ہیں؟"],
    "gaps": ["क्या जानकारी गायब है?", "कोणती माहिती गहाळ आहे?", "کیا معلومات غائب ہیں؟"],
    "hypotheses": ["परिकल्पना क्या हैं?", "गृहीतके कोणती आहेत?", "مفروضے کیا ہیں؟"],
    "location_query": ["निखिल भंडारी कहाँ था?", "निखिल भंडारी कुठे होता?", "Nikhil Bhandari کہاں تھا؟"],
    "evidence_lookup": ["कौन से सबूत हैं?", "कोणते पुरावे आहेत?", "کون سے ثبوت ہیں؟", "असलम मुलानी से संबंधित सबूत दिखाओ"],
    "impact_simulation": ["E12 हटाने पर क्या होगा?", "E12 काढल्यास काय होईल?", "E12 ہٹانے سے کیا ہوگا؟"],
    "case_overview": ["मामले का सारांश बताओ", "प्रकरणाचा सारांश सांगा", "کیس کا خلاصہ"],
    "entity_profile": ["निखिल भंडारी कौन है?", "Nikhil Bhandari کون ہے؟"],
}.items())
def test_every_kind_of_question_in_three_languages(intent, questions):
    assert {q: ask(q).intent for q in questions} == dict.fromkeys(questions, intent)


def test_names_in_a_question_that_the_case_knows_only_in_english():
    found = ask("निखिल भंडारी और असलम मुलानी का संबंध क्या है?")
    assert (found.params["a"], found.params["b"]) == ("Nikhil Bhandari", "Aslam Mulani")
    assert ask("उसने यह बात कबूल की").intent != "timeline"  # कब is a part of another word here


# ================================================ known people in other scripts

def test_known_people_are_recognised():
    def known(text):
        return [(f.name, w) for f, w in person_names.find_known(text, PEOPLE)]

    assert known("असलम मुलानी से बात हुई।") == [("Aslam Mulani", "असलम मुलानी")]
    assert known("तेजस वाघमारेला फोन आला") == [("Tejas Waghmare", "तेजस वाघमारेला")]     # with the Marathi ending
    assert known("میں نے اسلم ملانی کو دیکھا") == [("Aslam Mulani", "اسلم ملانی")]
    for other in ("असलम शेख से बात हुई।", "सलीम मुलानी आया", "असलम। मुलानी", "असलम को मुलानी", "मुलानी असलम", "Aslam Mulani", ""):
        assert known(other) == [], other
    assert person_names.find_known("ना रा आया", ["Na Ra", "R. Rao", "Li Wu"]) == []        # too short to be sure


def test_a_known_person_in_a_scan_is_suggested():
    text = "गवाह का बयान\nअसलम मुलानी से बात हुई।"
    found = RuleBasedExtractionProvider().extract(DocumentContent(1, "image", raw_text=text, pages=[{"page": 1, "text": text}]),
                                                  {"person": list(PEOPLE)})
    assert [(e.name, e.aliases, e.method) for e in found.entities if e.type == "person"] == [
        ("Aslam Mulani", ["असलम मुलानी"], "multilingual:known_in_case:hi")]


# ================================================ the timeline of a person

def test_a_date_behind_the_full_stop_belongs_to_the_sentence():
    assert split_sentences("सरिता नाईक पुण्यात दिसून आली. 2026-07-01 11:00") == ["सरिता नाईक पुण्यात दिसून आली. 2026-07-01 11:00"]
    assert split_sentences("He was seen in Pune. 05/07/2026 at 21:15 hrs.") == ["He was seen in Pune. 05/07/2026 at 21:15 hrs."]
    assert split_sentences("On 04/07/2026 he left. 05/07/2026 21:15") == ["On 04/07/2026 he left.", "05/07/2026 21:15"]
    assert split_sentences("He left. On 05/07/2026 he came. Then he slept.") == ["He left.", "On 05/07/2026 he came.", "Then he slept."]


def test_a_sighting_is_in_the_timeline_of_that_person(client, investigator, case):
    add(client, investigator, case, "towers.csv", "datetime,number,tower_location,lat,lng\n2026-07-01 10:00,9822044117,Swargate,18.5011,73.8586\n")
    add(client, investigator, case, "statement.txt", "On 05/07/2026 at 21:15 hrs, accused Nikhil Bhandari was seen at Swargate.\n")
    said = client.post(f"{API}/cases/{case}/copilot/ask", headers=investigator, json={"question": "What happened to Nikhil Bhandari?"}).json()
    assert said["intent"] == "timeline" and said["status"] == "answered"
    assert "1 event(s)" in said["answer_text"] and "2026-07-05 21:15" in said["answer_text"] and "at Swargate" in said["answer_text"]
    assert any(c["kind"] == "evidence" for c in said["citations"])
    person = next(e for e in client.get(f"{API}/cases/{case}/entities", headers=investigator).json() if e["canonical_name"] == "Nikhil Bhandari")
    page = client.get(f"{API}/cases/{case}/entities/{person['id']}", headers=investigator).json()
    events = page["events"]
    assert [(e["event_type"], e["location"], e["timestamp"][:16]) for e in events] == [("sighting", "Swargate", "2026-07-05T21:15")]


# ========================================== bank lines without the other side

STATEMENT = (f"Statement of Account No {ACC},,,\nDate,Narration,Debit,Credit\n10/07/2026,BY CASH DEPOSIT,,49500\n28/07/2026,NEFT CR 88213 OFFICE RENT,,46000\n"
             "29/07/2026,ATM WDL PUNE,10000,\n30/07/2026,UPI/DR/1/SAI/sai@okhdfc,1000,\n")


def test_such_lines_are_kept_and_mentioned():
    items, links, sheets = read(STATEMENT)
    own = items["account", ACC].details
    assert own["cash_in"] == [["2026-07-10", 49500.0]] and own["unnamed_in"] == [["2026-07-28", 46000.0]] and own["unnamed_out"] == [["2026-07-29", 10000.0]]
    assert len(links) == 1
    assert sheets[0]["notes"] == ["2 rows have no account on the other side, such as “NEFT CR 88213 OFFICE RENT”. The amounts count in the totals of "
                                  "this account, but are linked to nobody."]


def totals(client, headers, case) -> str:
    import pymupdf

    made = client.post(f"{API}/cases/{case}/reports", headers=headers, json={})
    assert made.status_code == 201, made.text
    pdf = client.get(f"{API}/cases/{case}/reports/{made.json()['id']}/download", headers=headers).content
    return " ".join(" ".join(p.get_text() for p in pymupdf.open(stream=pdf)).split())


def test_they_are_in_the_totals_of_the_report(client, investigator, case):
    add(client, investigator, case, "statement.csv", STATEMENT)
    text = totals(client, investigator, case)
    assert "95,500" in text and "11,000" in text and "Other side not named" in text


def test_a_payment_with_both_sides_elsewhere_is_not_counted_twice(client, investigator, case):
    add(client, investigator, case, "statement.csv", STATEMENT)
    # the same 46,000, booked a day earlier, and one more of the same size weeks before
    add(client, investigator, case, "transfers.csv", f"Date,From Account,To Account,Amount (INR),Mode\n27/07/2026,501008009,{ACC},46000,NEFT\n"
                                                     f"01/07/2026,501008009,{ACC},46000,NEFT\n")
    text = totals(client, investigator, case)
    assert "1,41,500" in text and "1,87,500" not in text  # 49,500 + 46,000 + 46,000
