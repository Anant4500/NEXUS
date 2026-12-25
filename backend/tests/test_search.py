"""Finding people, numbers, files and findings, however they are typed.

All names and numbers are made up.
"""

from __future__ import annotations

import time

import pytest

API = "/api/v1"


@pytest.fixture(scope="module")
def case(client, investigator):
    """A case with accepted data, a file nobody reviewed, and an analysis."""
    case_id = client.post(f"{API}/cases", headers=investigator,
                          json={"title": "Operation Quillfeather"}).json()["id"]

    def upload(name, text):
        r = client.post(f"{API}/cases/{case_id}/documents", headers=investigator, files={"file": (name, text.encode())})
        assert r.status_code == 201, r.text
        for _ in range(300):
            if client.get(f"{API}/documents/{r.json()['id']}/status",
                          headers=investigator).json()["processing_status"] == "PROCESSED":
                break
            time.sleep(0.05)
        return client.get(f"{API}/documents/{r.json()['id']}/extraction", headers=investigator).json()

    for name, text in (("owners.csv", "Name,Mobile,Vehicle No\nPesi Quillwala,+91 98765 01234,MH-12-ZX-4321\n"),
                       ("hindi.txt", "आरोपी सुनील देशमुख ने फोन किया।\n")):
        found = upload(name, text)
        for category, key in (("entity", "entities"), ("relationship", "relationships")):
            ids = [x["id"] for x in found[key]]
            if ids:
                client.post(f"{API}/cases/{case_id}/review/bulk", headers=investigator,
                            json={"category": category, "action": "confirm", "item_ids": ids})
    upload("notes 100%.txt", "The witness Farzana Quillani called 98765 05678 from the zebra crossing.\n")
    client.post(f"{API}/cases/{case_id}/analysis/run", headers=investigator)
    return case_id


@pytest.fixture()
def find(client, investigator, case):
    def run(q, headers=None, **params):
        r = client.get(f"{API}/search", params={"q": q, **params}, headers=headers or investigator)
        assert r.status_code == 200, r.text
        return [(x["result_type"], x["label"]) for x in r.json()["results"] if x["case_id"] == case]
    return run


@pytest.mark.parametrize("typed", ["9876501234", "+91 98765 01234", "+919876501234", "98765 01234", "098765-01234",
                                   "98765 012", "765012"])
def test_a_phone_in_any_form(find, typed):
    assert ("entity", "9876501234") in find(typed)


@pytest.mark.parametrize("typed", ["MH12ZX4321", "mh 12 zx 4321", "MH-12-ZX-4321"])
def test_a_vehicle_in_any_form(find, typed):
    assert ("entity", "MH12ZX4321") in find(typed)


@pytest.mark.parametrize("typed", ["quillwala", "Pesi Quillwala", "Quillwala Pesi", "pesi quill"])
def test_words_in_any_order(find, typed):
    assert ("entity", "Pesi Quillwala") in find(typed)


def test_all_words_have_to_match(find):
    assert find("Pesi Farzana") == []


@pytest.mark.parametrize("typed", ["Sunil Deshmukh", "सुनील", "सुनील देशमुख", "deshmukh"])
def test_a_name_in_either_script(find, typed):
    assert ("entity", "Sunil Deshmukh") in find(typed)


def test_the_text_of_a_file(client, investigator, find, case):
    assert ("document", "notes 100%.txt") in find("zebra crossing")
    r = client.get(f"{API}/search", params={"q": "9876505678", "case_id": case}, headers=investigator).json()
    hit = next(x for x in r["results"] if x["result_type"] == "document")
    assert "called 98765 05678 from" in hit["sub"]  # written differently there


def test_a_vehicle_in_the_text_of_a_file(find):
    assert ("document", "owners.csv") in find("mh12zx4321")  # MH-12-ZX-4321 there


def test_items_nobody_reviewed_yet_are_marked(find):
    found = find("Farzana Quillani")
    assert ("candidate", "Farzana Quillani") in found and ("entity", "Farzana Quillani") not in found


def test_links_and_cases(find):
    assert ("relationship", "Pesi Quillwala — owns — 9876501234") in find("quillwala 98765")
    assert find("quillfeather")[0][0] == "case"


def test_special_characters_are_just_characters(find):
    assert find("100%") == [("document", "notes 100%.txt")]
    assert ("entity", "9876501234") not in find("%")
    assert find("_") == [] and find("'; DROP TABLE x --") == []


def test_results_open_the_right_page(client, investigator, case):
    r = client.get(f"{API}/search", params={"q": "quillwala", "case_id": case}, headers=investigator).json()
    urls = {x["result_type"]: x["url"] for x in r["results"]}
    assert urls["evidence"].startswith(f"/cases/{case}/evidence?evidence=")
    assert urls["entity"].startswith(f"/cases/{case}/entities/")
    assert r["counts_by_type"]["entity"] == 1


def test_outsiders_find_nothing(find, investigator_b, client, case):
    for typed in ("quillwala", "9876501234", "zebra crossing", "Farzana", "quillfeather", "सुनील देशमुख"):
        assert find(typed, headers=investigator_b) == []
    r = client.get(f"{API}/search", params={"q": "x", "case_id": case}, headers=investigator_b)
    assert r.status_code == 404
