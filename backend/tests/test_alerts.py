"""The bell: who hears about what, and that nobody hears too much."""

from __future__ import annotations

import uuid

import pytest

from app.core.database import SessionLocal
from app.models import User
from auth_helpers import ROLE_IDENTITIES
from test_case_flow import API, Work


def person(label: str) -> int:
    with SessionLocal() as db:
        return db.query(User).filter(User.email == ROLE_IDENTITIES[label]["email"]).one().id


@pytest.fixture()
def case(client, investigator):
    return client.post(f"{API}/cases", headers=investigator, json={"title": "Bell check"}).json()


@pytest.fixture()
def lead(client, investigator, case):
    return Work(client, investigator, case["id"])


@pytest.fixture()
def bell(client, case):
    """The alerts of a person about this case."""
    def ring(headers, kind=None):
        r = client.get(f"{API}/alerts", headers=headers)
        assert r.status_code == 200, r.text
        return [a for a in r.json()["items"] if a["case_number"] == case["case_number"] and kind in (None, a["kind"])]
    return ring


def join(client, headers, case, label="INVESTIGATOR_B", role="MEMBER"):
    r = client.post(f"{API}/cases/{case['id']}/team", headers=headers, json={"user_id": person(label), "team_role": role})
    assert r.status_code == 201, r.text


def test_being_added_to_a_team(client, investigator, investigator_b, case, bell):
    assert bell(investigator_b) == []
    join(client, investigator, case)
    (alert,) = bell(investigator_b)
    assert alert["title"] == "Test Investigator added you to the team"
    assert alert["link"] == f"/cases/{case['id']}" and alert["unread"] and alert["case_title"] == "Bell check"
    client.patch(f"{API}/cases/{case['id']}/team/{person('INVESTIGATOR_B')}", headers=investigator, json={"team_role": "LEAD"})
    assert bell(investigator_b)[0]["title"] == "Test Investigator made you a lead of the team"
    assert bell(investigator) == []  # nobody is told what they did themselves


def test_what_happened_before_joining_is_not_told(client, investigator, investigator_b, case, lead, bell):
    lead.upload("Kavita Rane was seen at Katraj.\n", "early.txt")
    join(client, investigator, case)
    assert [a["kind"] for a in bell(investigator_b)] == ["team"]
    lead.upload("Kavita Rane was seen at Swargate.\n", "late.txt")
    assert bell(investigator_b, "files")[0]["title"] == "late.txt is ready to review"


def test_a_finished_file_and_its_alert_are_saved_together(client, investigator, investigator_b, case, lead, bell, monkeypatch):
    """The alert used to be written a moment after the file was finished. If
    the program stopped in between, nobody ever heard of the file."""
    from app.services import case_processing
    join(client, investigator, case)
    seen = []
    settle = case_processing.settle

    def look_first(db, *a, **k):  # the first thing that happens after the file is saved
        seen.append([x["title"] for x in bell(investigator_b, "files")])
        return settle(db, *a, **k)
    monkeypatch.setattr(case_processing, "settle", look_first)
    lead.upload("Kavita Rane was seen at Katraj.\n", "a.txt")
    assert ["a.txt is ready to review"] in seen


def test_leaving_a_team_ends_its_alerts(client, investigator, investigator_b, case, lead, bell):
    join(client, investigator, case)
    lead.upload("Kavita Rane was seen at Katraj.\n", "a.txt")
    assert len(bell(investigator_b)) == 2
    client.delete(f"{API}/cases/{case['id']}/team/{person('INVESTIGATOR_B')}", headers=investigator)
    (alert,) = bell(investigator_b)
    assert alert["title"] == "Test Investigator took you off the team"
    assert alert["link"] is None and alert["case_title"] is None  # they may not open it any more


def test_files_are_told_to_everybody_and_kept_together(client, investigator, investigator_b, case, lead, bell):
    join(client, investigator, case)
    lead.upload("Kavita Rane was seen at Katraj.\n", "one.txt")
    (alert,) = bell(investigator, "files")
    assert alert["title"] == "one.txt is ready to review" and alert["detail"].endswith("found.")
    for n in range(3):
        lead.upload(f"Kavita Rane was seen at Katraj on 2026-06-1{n} 10:00.\n", f"more{n}.txt")
    (alert,) = bell(investigator_b, "files")
    assert alert["title"] == "4 files are ready to review" and alert["detail"].startswith("From Test Investigator. ")
    assert alert["link"] == f"/cases/{case['id']}/review"


def test_a_file_that_cannot_be_read(lead, investigator, bell):
    lead.upload(b"%PDF-1.4 this is not really a pdf", "broken.pdf")
    (alert,) = bell(investigator, "files")
    assert alert["title"] == "broken.pdf could not be read" and alert["detail"]


def test_a_table_that_needs_help(lead, investigator, bell):
    found = lead.upload("alpha,beta\n1,2\n3,4\n", "strange.csv")
    assert found["document"]["read_as"] == "unclear"
    assert bell(investigator, "files")[0]["title"] == "strange.csv: say what its columns mean"


def test_analysis_report_and_closing(client, investigator, investigator_b, case, lead, bell):
    join(client, investigator, case)
    lead.accept_all(lead.upload("Name,Mobile\nRamesh Kumar,9822044117\n", "a.csv"))
    assert lead.analyse().json()["status"] == "completed"
    lead.analyse()  # nothing new: no second alert
    client.post(f"{API}/cases/{case['id']}/reports", headers=investigator)
    client.post(f"{API}/cases/{case['id']}/close", headers=investigator)
    assert [(a["title"], a["detail"]) for a in bell(investigator_b) if a["kind"] != "files"][:3] == [
        ("Test Investigator closed the case", ""), ("Test Investigator made report 1", ""),
        ("Test Investigator ran the analysis", "No suspicious patterns and no contradictions.")]


def test_people_outside_the_team_hear_nothing(client, investigator_b, supervisor, admin, analyst, lead, bell):
    lead.upload("Kavita Rane was seen at Katraj.\n", "a.txt")
    for headers in (investigator_b, supervisor, admin, analyst):
        assert bell(headers) == []


def test_reading_the_alerts(client, investigator, investigator_b, case, lead, bell):
    join(client, investigator, case)
    lead.upload("Kavita Rane was seen at Katraj.\n", "a.txt")
    everything = client.get(f"{API}/alerts", headers=investigator_b).json()
    assert everything["unread"] >= 2
    newest = everything["items"][0]["id"]
    assert client.post(f"{API}/alerts/seen", headers=investigator_b, json={"up_to": newest}).status_code == 204
    assert client.get(f"{API}/alerts", headers=investigator_b).json()["unread"] == 0
    # an older number does not bring them back, and other people are not affected
    client.post(f"{API}/alerts/seen", headers=investigator_b, json={"up_to": 1})
    assert client.get(f"{API}/alerts", headers=investigator_b).json()["unread"] == 0
    assert bell(investigator, "files")[0]["unread"]
    lead.upload("Kavita Rane was seen at Swargate.\n", "b.txt")
    assert client.get(f"{API}/alerts", headers=investigator_b).json()["unread"] == 1


def test_switching_kinds_off(client, investigator, lead, bell):
    lead.upload("Kavita Rane was seen at Katraj.\n", "a.txt")
    assert bell(investigator, "files")
    r = client.put(f"{API}/alerts/settings", headers=investigator, json={"off": ["files"]})
    assert r.status_code == 200 and r.json()["off"] == ["files"]
    assert bell(investigator, "files") == []
    assert client.put(f"{API}/alerts/settings", headers=investigator, json={"off": ["nonsense"]}).status_code == 422
    client.put(f"{API}/alerts/settings", headers=investigator, json={"off": []})
    assert bell(investigator, "files")


def test_administrators_hear_of_people_who_ask_for_an_account(client, admin, supervisor):
    email = f"new-{uuid.uuid4().hex[:8]}@agency.gov.in"
    r = client.post(f"{API}/auth/signup", json={"name": "Kiran Shah", "email": email, "password": "Quiet-Lantern-48-boat"})
    assert r.status_code == 202, r.text

    def asking(headers):
        return [a for a in client.get(f"{API}/alerts", headers=headers).json()["items"] if a["detail"] == email]
    (alert,) = asking(admin)
    assert alert["title"] == "Kiran Shah asks for an account" and alert["link"] == "/users"
    assert asking(supervisor) == []
    with SessionLocal() as db:
        user_id = db.query(User).filter(User.email == email).one().id
    client.patch(f"{API}/users/{user_id}", headers=admin, json={"is_active": True})
    assert asking(admin) == []  # done
