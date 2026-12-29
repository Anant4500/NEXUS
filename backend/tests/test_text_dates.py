"""Dates and times in FIRs and statements, the way they are written in India,
and what they are needed for: noticing that two statements disagree.

All names are made up.
"""

from __future__ import annotations

import pytest

from app.services import text_dates
from app.services.entity_extraction import DocumentContent, RuleBasedExtractionProvider, split_sentences

from test_evidence_tables import accept_everything, upload

API = "/api/v1"


@pytest.mark.parametrize("written", [
    "On 2026-07-05 21:15, he left.", "On 2026-07-05T21:15 he left.", "On 05/07/2026 21:15, he left.", "On 5/7/2026 at 21:15 he left.",
    "On 05-07-2026 at 21:15 hrs, he left.", "On 05.07.2026 at about 21.15 hrs. he left.", "On 05/07/2026 at 2115 hrs he left.",
    "On 5 July 2026 at 9.15 pm, he left.", "On 5th July, 2026 at around 9:15 PM he left.", "On 05-Jul-2026, 9:15 p.m. he left.",
    "On July 5, 2026 at 21:15 he left.", "At 21:15 hrs on 05/07/2026 he left.", "At about 9.15 pm on 5 July 2026 he left.",
    "He left on the 5th of July 2026 (21:15).", "05/07/2026 time: 21:15 he left"])
def test_one_moment_in_many_ways(written):
    assert text_dates.main_moment(written).stamp == "2026-07-05 21:15"


@pytest.mark.parametrize("written, stamp", [
    ("On 05/07/2026 he left.", "05/07/2026"), ("On 5 July 2026 he left.", "05/07/2026"), ("On 05/07/2026 at 9 am he left.", "2026-07-05 09:00"),
    ("On 05/07/2026 at 12.05 am he left.", "2026-07-05 00:05"), ("On 05/07/2026 at 12 pm he left.", "2026-07-05 12:00"),
    ("On 2026-07-05 21:15:40 he left.", "2026-07-05 21:15:40"),
    # the time belongs to something else, or is none
    ("On 05/07/2026 he paid 21.50 rupees.", "05/07/2026"), ("On 05/07/2026 he left with 2115 rupees.", "05/07/2026"),
    ("On 05/07/2026 at 47 Market Road he left.", "05/07/2026"), ("On 05/07/2026 at 25:70 he left.", "05/07/2026")])
def test_with_and_without_a_time(written, stamp):
    assert text_dates.main_moment(written).stamp == stamp


@pytest.mark.parametrize("text", [
    "He called 98220-44117-2026.", "FIR No 123/2026 was filed.", "Bill 31/02/2026 is wrong.", "He was born on 05/07/1990.", "Date of birth: 5 July 1990.",
    "Account 50100123456789.", "May 2026 was hot.", "In July 2026 he left.", "Vehicle MH12AB2026.", "Section 420/34/2026-27 applies."])
def test_not_a_date(text):
    assert text_dates.find(text) == []


def test_two_dates_keep_their_own_times():
    found = text_dates.find("From 05/07/2026 21:15 to 06/07/2026 at 8 am he was away.")
    assert [m.stamp for m in found] == ["2026-07-05 21:15", "2026-07-06 08:00"]
    assert text_dates.without_dates("Seen on 05/07/2026 at 21:15 hrs in Pune") == "Seen on  in Pune"


def test_hrs_with_a_full_stop():
    assert split_sentences("Seen at 21:15 hrs. on 05/07/2026 in Pune. He left at 22:00 hrs. Then he slept.") == [
        "Seen at 21:15 hrs. on 05/07/2026 in Pune.", "He left at 22:00 hrs.", "Then he slept."]


def sightings(text: str):
    found = RuleBasedExtractionProvider().extract(DocumentContent(1, "text", raw_text=text, lines=list(enumerate(text.splitlines(), 1))),
                                                  {"person": ["Nikhil Bhandari"], "location": ["Swargate"]})
    return [(c.subject_name, c.object_name, c.event_time) for c in found.claims], [e.name for e in found.entities if e.type == "event"]


@pytest.mark.parametrize("text", [
    "On 05/07/2026 at 21:15 hrs, Nikhil Bhandari was seen at Swargate.", "Nikhil Bhandari was seen at Swargate on 5 July 2026 at 9.15 pm.",
    "At about 9.15 pm on 05-07-2026, Nikhil Bhandari was seen at Swargate."])
def test_a_sighting_gets_its_time(text):
    claims, events = sightings(text)
    assert claims == [("Nikhil Bhandari", "Swargate", "2026-07-05 21:15")]
    assert events[0].startswith("2026-07-05 21:15 — ") and "Nikhil Bhandari was seen at Swargate" in events[0]


def test_a_sighting_without_a_time_is_no_sighting_at_midnight():
    claims, events = sightings("On 05/07/2026, Nikhil Bhandari was seen at Swargate.")
    assert claims == [] and events == ["05/07/2026 — Nikhil Bhandari was seen at Swargate."]


def test_two_ordinary_statements_that_disagree(client, investigator):
    case = client.post(f"{API}/cases", headers=investigator, json={"title": "Two statements"}).json()["id"]

    def add(name: str, text: str) -> None:
        doc = upload(client, investigator, case, name, text)
        same = client.get(f"{API}/cases/{case}/review/queue", headers=investigator).json()["potential_duplicates"]
        for match in same:
            r = client.post(f"{API}/documents/{doc}/extraction/matches/{match['match_id']}/accept", headers=investigator, json={})
            assert r.status_code == 200, r.text
        accept_everything(client, investigator, case, doc)

    add("towers.csv", "datetime,number,tower_location,lat,lng\n2026-07-01 10:00,9822044117,Swargate,18.5011,73.8586\n"
                      "2026-07-02 10:00,9822044117,Hadapsar,18.5089,73.9260\n")
    add("fir.txt", "On 05/07/2026 at 21:20 hrs, accused Nikhil Bhandari was seen at Hadapsar.\n")
    add("statement.txt", "On 5 July 2026 at 9.15 pm, Nikhil Bhandari was seen at Swargate.\n")
    assert client.post(f"{API}/cases/{case}/analysis/run", headers=investigator, json={}).status_code == 200
    found = client.get(f"{API}/cases/{case}/investigation/contradictions", headers=investigator).json()["current_findings"]
    assert len(found) == 1 and "Nikhil Bhandari — Swargate vs Hadapsar, 5 Jul 2026, 21:15" in found[0]["title"]
