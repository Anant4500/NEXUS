"""Working on a case as a team, and keeping everybody else out.

The sweeps at the top read the list of routes from the application itself.
A route added later is therefore tested automatically: if it forgets to
check who may see the case, these tests fail.
"""

from __future__ import annotations

import threading
import time
import uuid
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.core.database import SessionLocal
from app.main import app
from app.models import (AuditLog, CaseMember, Document, Entity, EntityCandidate,
                        Evidence, Relationship, User)
from auth_helpers import ROLE_IDENTITIES

API = "/api/v1"
MARK = "Zorawar" + uuid.uuid4().hex[:6]      # a name that exists in one case only


def user_id(label: str) -> int:
    with SessionLocal() as db:
        return db.scalar(select(User.id).where(User.email == ROLE_IDENTITIES[label]["email"]))


def new_case(client, headers, title="Team test") -> dict:
    r = client.post(f"{API}/cases", headers=headers, json={"title": title})
    assert r.status_code == 201, r.text
    return r.json()


def upload(client, headers, case_id, text, name="notes.csv"):
    r = client.post(f"{API}/cases/{case_id}/documents", headers=headers,
                    files={"file": (name, text.encode(), "text/csv")})
    assert r.status_code == 201, r.text
    doc = r.json()
    for _ in range(150):
        status = client.get(f"{API}/documents/{doc['id']}/status", headers=headers).json()
        if status["processing_status"] in ("PROCESSED", "FAILED"):
            assert status["processing_status"] == "PROCESSED", status
            return doc
        time.sleep(0.05)
    raise AssertionError("the document was never processed")


def add(client, headers, case_id, label, role="MEMBER"):
    return client.post(f"{API}/cases/{case_id}/team", headers=headers,
                       json={"user_id": user_id(label), "team_role": role})


def code(response) -> str:
    return response.json()["error"]["code"]


@pytest.fixture(scope="module")
def secret(client, investigator):
    """A case led by INVESTIGATOR that nobody else is on, with real content."""
    case = new_case(client, investigator, f"Operation {MARK}")
    doc = upload(client, investigator, case["id"],
                 f"name,phone\n{MARK} Singh,9822011111\nMeena {MARK},9822022222\n",
                 name=f"{MARK}.csv")
    cands = client.get(f"{API}/documents/{doc['id']}/extraction", headers=investigator).json()["entities"]
    for c in cands[:3]:
        r = client.post(f"{API}/documents/{doc['id']}/extraction/candidates/{c['id']}/accept",
                        headers=investigator)
        assert r.status_code == 200, r.text
    return SimpleNamespace(id=case["id"], number=case["case_number"], doc=doc["id"],
                           candidate=cands[3]["id"])


# ============================================================ route sweeps

def _sample(schema: dict, spec: dict):
    """A value that satisfies a JSON schema well enough to pass validation."""
    if "$ref" in schema:
        return _sample(spec["components"]["schemas"][schema["$ref"].rsplit("/", 1)[1]], spec)
    for key in ("anyOf", "allOf"):
        if key in schema:
            return _sample(schema[key][0], spec)
    if "enum" in schema:
        return schema["enum"][0]
    kind = schema.get("type")
    if kind == "object" and isinstance(schema.get("additionalProperties"), dict):
        return {"0": _sample(schema["additionalProperties"], spec)}
    if kind == "array" and "items" in schema:
        return [_sample(schema["items"], spec)]
    if kind == "object":
        return {name: _sample(prop, spec) for name, prop in schema.get("properties", {}).items()
                if name in schema.get("required", [])}
    return {"integer": 1, "number": 1.0, "boolean": True, "string": "sample",
            "array": [1]}.get(kind, "sample")


def case_routes():
    """Every (method, path, operation) that names a case or a document."""
    spec = app.openapi()
    for path, methods in spec["paths"].items():
        if "{case_id}" in path or "{document_id}" in path:
            for method, operation in methods.items():
                yield method.upper(), path, operation, spec


def call(client, headers, secret, method, path, operation, spec):
    url = path.replace("{case_id}", str(secret.id)).replace("{document_id}", str(secret.doc))
    url = url.replace("{candidate_id}", str(secret.candidate))
    while "{" in url:
        url = url[:url.index("{")] + "1" + url[url.index("}") + 1:]
    kwargs: dict = {"headers": headers, "params": {
        p["name"]: _sample(p["schema"], spec) for p in operation.get("parameters", [])
        if p["in"] == "query" and p.get("required")}}
    content = operation.get("requestBody", {}).get("content", {})
    if "multipart/form-data" in content:
        kwargs["files"] = {"file": ("x.txt", b"hello", "text/plain")}
    elif "application/json" in content:
        kwargs["json"] = _sample(content["application/json"]["schema"], spec)
    return client.request(method, url, **kwargs)


def test_an_outsider_gets_not_found_on_every_route(client, investigator_b, secret):
    checked, open_routes = 0, []
    for method, path, operation, spec in case_routes():
        r = call(client, investigator_b, secret, method, path, operation, spec)
        checked += 1
        if r.status_code != 404 or code(r) not in ("CASE_NOT_FOUND", "DOCUMENT_NOT_FOUND"):
            open_routes.append(f"{method} {path} -> {r.status_code} {r.text[:80]}")
    assert open_routes == []
    assert checked > 60        # the sweep really found the routes
    with SessionLocal() as db:  # and nothing was changed along the way
        assert db.get(Document, secret.doc) is not None
        assert db.get(EntityCandidate, secret.candidate).status == "PENDING"


def test_the_sweep_uses_ids_that_really_exist(client, investigator, secret):
    """Control: the same requests find the case when the lead makes them."""
    for method, path, operation, spec in case_routes():
        if method == "GET":
            r = call(client, investigator, secret, method, path, operation, spec)
            if r.status_code == 404:
                assert code(r) not in ("CASE_NOT_FOUND", "DOCUMENT_NOT_FOUND"), path


def test_without_signing_in_every_route_is_closed(client, secret):
    for method, path, operation, spec in case_routes():
        assert call(client, {}, secret, method, path, operation, spec).status_code == 401, path


def test_lists_and_search_show_an_outsider_nothing(client, investigator, investigator_b, secret):
    lists = [p for p, m in app.openapi()["paths"].items()
             if p.startswith(API) and "get" in m and "{" not in p and p != f"{API}/users"]
    assert f"{API}/cases" in lists and f"{API}/entities" in lists and f"{API}/search" in lists
    for path in lists:
        r = client.get(path, headers=investigator_b, params={"q": MARK})
        body = r.text.replace(f'"query":"{MARK}"', "")
        assert r.status_code == 200, (path, r.text[:200])
        assert MARK not in body and secret.number not in body, path
        if path.rsplit("/", 1)[1] in ("documents", "entities", "evidence", "search", "timeline"):
            assert client.get(path, headers=investigator_b,
                              params={"case_id": secret.id, "q": MARK}).status_code == 404, path
    # control: the lead does find it
    assert MARK in client.get(f"{API}/entities", headers=investigator).text
    found = client.get(f"{API}/search", headers=investigator, params={"q": MARK}).json()
    assert {"case", "entity", "document"} <= {hit["result_type"] for hit in found["results"]}


@pytest.mark.parametrize("word", ["Pune", "Vikram", "OWNS", "fir", "contradiction", "Kurla", "a"])
def test_search_works(client, investigator, word):
    r = client.get(f"{API}/search", headers=investigator, params={"q": word})
    assert r.status_code == 200, r.text
    assert r.json()["results"]


# ================================================================ analysts

READ_ONLY_POSTS = {f"{API}/cases/{{case_id}}/copilot/nlq/search"}


def test_an_analyst_on_the_team_can_read_but_change_nothing(client, investigator, analyst):
    case = new_case(client, investigator)
    doc = upload(client, investigator, case["id"], "name,phone\nReader Test,9822033333\n")
    cand = client.get(f"{API}/documents/{doc['id']}/extraction", headers=investigator).json()["entities"][0]
    target = SimpleNamespace(id=case["id"], doc=doc["id"], candidate=cand["id"])
    assert client.get(f"{API}/cases/{case['id']}", headers=analyst).status_code == 404
    assert add(client, investigator, case["id"], "ANALYST").status_code == 201

    detail = client.get(f"{API}/cases/{case['id']}", headers=analyst).json()
    assert detail["my_access"] == {"team_role": "MEMBER", "can_edit": False, "can_manage": False}
    writable = []
    for method, path, operation, spec in case_routes():
        if path.endswith("/team/{user_id}"):
            continue            # leaving the team is allowed; tested below
        r = call(client, analyst, target, method, path, operation, spec)
        if method == "GET":
            assert r.status_code != 403 or path.endswith("/team/people"), path
        elif path not in READ_ONLY_POSTS and r.status_code != 403:
            writable.append(f"{method} {path} -> {r.status_code}")
    assert writable == []


def test_an_analyst_cannot_change_the_shared_corpus(client, analyst):
    for path, body in (("quick-add", {"kind": "fir", "fields": {}}), ("new", None)):
        assert client.post(f"/api/case/{path}", headers=analyst, json=body).status_code == 403
    assert client.get("/api/stats", headers=analyst).status_code == 200


# ============================================================ other cases

def _confirmed(case_id, *names, label="CALLED"):
    """Confirmed people in a case, the first linked to each of the others."""
    with SessionLocal() as db:
        people = [Entity(case_id=case_id, entity_type="person", canonical_name=n) for n in names]
        db.add_all(people)
        db.flush()
        db.add_all([Relationship(case_id=case_id, source_entity_id=people[0].id,
                                 target_entity_id=p.id, relationship_type=label, confidence=0.9)
                    for p in people[1:]])
        db.commit()


def test_a_shared_name_does_not_reveal_another_teams_case(
        client, investigator, investigator_b, supervisor):
    shared = f"Shared {uuid.uuid4().hex[:6]}"
    theirs, mine = new_case(client, investigator, "Theirs"), new_case(client, investigator_b, "Mine")
    _confirmed(theirs["id"], shared, "Hidden One", "Hidden Two", "Hidden Three")
    _confirmed(mine["id"], shared, "Visible One", "Visible Two", "Visible Three")
    base = f"{API}/cases/{mine['id']}"
    assert client.post(f"{base}/graph/analyze", headers=investigator_b).status_code == 200
    assert client.post(f"{base}/investigation/analyze", headers=investigator_b).status_code == 200
    assert client.post(f"{base}/snapshots", headers=investigator_b, json={}).status_code == 201

    def reads():
        for path in ("", "/graph", "/graph/findings", "/graph/metrics", "/graph/bridges",
                     "/graph/clusters", "/graph/cross-case", "/investigation/findings",
                     "/investigation/hypotheses", "/snapshots", "/summary", "/audit"):
            yield path, client.get(base + path, headers=investigator_b)
        yield "ask", client.post(f"{base}/copilot/ask", headers=investigator_b,
                                 json={"question": f"Show the profile for {shared}"})
        yield "search", client.get(f"{API}/search", headers=investigator_b, params={"q": shared})

    for path, r in reads():
        assert r.status_code == 200, (path, r.text)
        assert theirs["case_number"] not in r.text and "Hidden" not in r.text, path
    metrics = client.get(f"{base}/graph/metrics", headers=investigator_b).json()["metrics"]
    assert {m["cross_case_reach"] for m in metrics} == {1}      # not even a count

    # someone who may see both cases is shown the link
    link = client.get(f"{base}/graph/cross-case", headers=supervisor).json()["connections"]
    assert [c["case_number"] for c in link] == [theirs["case_number"]]
    # so is the investigator once they are on both teams...
    assert add(client, investigator, theirs["id"], "INVESTIGATOR_B").status_code == 201
    link = client.get(f"{base}/graph/cross-case", headers=investigator_b).json()["connections"]
    assert [c["case_number"] for c in link] == [theirs["case_number"]]
    # ...but it is still not stored, because other members may not know the case
    assert theirs["case_number"] not in client.get(f"{base}/graph/findings", headers=supervisor).text


def test_real_cases_are_not_compared_with_demo_cases(client, investigator):
    case = new_case(client, investigator)
    _confirmed(case["id"], "Aarav Mehta", "Rohan Deshmukh", "Kabir Shah")     # demo names
    assert client.get(f"{API}/cases/{case['id']}/graph/cross-case",
                      headers=investigator).json()["connections"] == []
    assert client.get(f"{API}/cases/{case['id']}", headers=investigator).json()["cross_case_links"] == []


# ================================================================ the team

def test_whoever_opens_a_case_leads_it(client, investigator):
    case = new_case(client, investigator)
    me = client.get(f"{API}/auth/me", headers=investigator).json()
    team = client.get(f"{API}/cases/{case['id']}/team", headers=investigator).json()
    assert [(m["user_id"], m["team_role"]) for m in team] == [(me["id"], "LEAD")]
    assert case["lead_names"] == [me["name"]] and case["team_size"] == 1
    detail = client.get(f"{API}/cases/{case['id']}", headers=investigator).json()
    assert detail["my_access"] == {"team_role": "LEAD", "can_edit": True, "can_manage": True}


def test_two_investigators_work_on_one_case(client, investigator, investigator_b):
    case = new_case(client, investigator)
    url = f"{API}/cases/{case['id']}"
    assert client.get(url, headers=investigator_b).status_code == 404
    assert add(client, investigator, case["id"], "INVESTIGATOR_B").status_code == 201
    assert case["id"] in [c["id"] for c in client.get(f"{API}/cases", headers=investigator_b).json()]

    # the second investigator uploads, the first reviews, both see who did what
    doc = upload(client, investigator_b, case["id"], "name,phone\nTeam Work,9822044444\n")
    names = {label: client.get(f"{API}/auth/me", headers=h).json()["name"]
             for label, h in (("A", investigator), ("B", investigator_b))}
    listed = client.get(f"{url}/documents", headers=investigator).json()[0]
    assert listed["uploaded_by_name"] == names["B"]
    extraction = f"{API}/documents/{doc['id']}/extraction"
    # the review page draws its title and state from this
    assert client.get(extraction, headers=investigator).json()["document"]["filename"] == "notes.csv"
    cand = client.get(extraction, headers=investigator).json()["entities"][0]
    assert client.post(f"{extraction}/candidates/{cand['id']}/accept", headers=investigator).status_code == 200
    seen = next(e for e in client.get(extraction, headers=investigator_b).json()["entities"]
                if e["id"] == cand["id"])
    assert seen["status"] == "ACCEPTED" and seen["decided_by_name"] == names["A"]

    # too late: the second person is told who was first
    r = client.post(f"{extraction}/candidates/{cand['id']}/reject", headers=investigator_b)
    assert r.status_code == 409 and names["A"] in r.json()["error"]["message"]


def test_only_the_lead_or_oversight_manages_the_team(client, investigator, investigator_b, supervisor):
    case = new_case(client, investigator)
    team = f"{API}/cases/{case['id']}/team"
    add(client, investigator, case["id"], "INVESTIGATOR_B")
    for r in (add(client, investigator_b, case["id"], "ANALYST"),
              client.get(f"{team}/people", headers=investigator_b),
              client.patch(f"{team}/{user_id('INVESTIGATOR_B')}", headers=investigator_b, json={"team_role": "LEAD"}),
              client.delete(f"{team}/{user_id('INVESTIGATOR')}", headers=investigator_b),
              client.post(f"{API}/cases/{case['id']}/close", headers=investigator_b)):
        assert r.status_code == 403 and code(r) == "NOT_CASE_LEAD"
    assert add(client, supervisor, case["id"], "ANALYST").status_code == 201
    assert client.post(f"{API}/cases/{case['id']}/close", headers=investigator).status_code == 200


def test_the_person_picker(client, investigator):
    case = new_case(client, investigator)
    url = f"{API}/cases/{case['id']}/team/people"
    people = client.get(url, headers=investigator).json()
    emails = {p["email"] for p in people}
    assert ROLE_IDENTITIES["INVESTIGATOR"]["email"] not in emails          # already on it
    assert "synthetic-data@nexus.local" not in emails                       # not a person
    hits = client.get(url, headers=investigator, params={"q": "test investigator_b"}).json()
    assert [p["id"] for p in hits] == [user_id("INVESTIGATOR_B")]
    add(client, investigator, case["id"], "INVESTIGATOR_B")
    assert client.get(url, headers=investigator, params={"q": "investigator_b"}).json() == []


def test_adding_rules(client, investigator, admin):
    case = new_case(client, investigator)
    team = f"{API}/cases/{case['id']}/team"
    assert add(client, investigator, case["id"], "INVESTIGATOR_B").status_code == 201
    assert code(add(client, investigator, case["id"], "INVESTIGATOR_B")) == "ALREADY_ON_TEAM"
    assert code(add(client, investigator, case["id"], "ANALYST", "LEAD")) == "ANALYST_CANNOT_LEAD"
    gone = client.post(f"{API}/users", headers=admin, json={
        "name": "Left Already", "email": f"left-{uuid.uuid4().hex[:6]}@agency.gov.in"}).json()["user"]
    client.patch(f"{API}/users/{gone['id']}", headers=admin, json={"is_active": False})
    for uid in (gone["id"], 10**6):
        r = client.post(team, headers=investigator, json={"user_id": uid})
        assert r.status_code == 404 and code(r) == "USER_NOT_FOUND"
    demo = next(c for c in client.get(f"{API}/cases", headers=admin).json() if c["is_synthetic"])
    assert code(add(client, admin, demo["id"], "INVESTIGATOR")) == "DEMO_CASE"


def test_removing_someone_takes_effect_at_once(client, investigator, investigator_b):
    case = new_case(client, investigator)
    add(client, investigator, case["id"], "INVESTIGATOR_B")
    b = user_id("INVESTIGATOR_B")
    assert client.get(f"{API}/cases/{case['id']}", headers=investigator_b).status_code == 200
    assert client.delete(f"{API}/cases/{case['id']}/team/{b}", headers=investigator).status_code == 204
    assert client.get(f"{API}/cases/{case['id']}", headers=investigator_b).status_code == 404


def test_a_case_always_keeps_a_lead(client, investigator, investigator_b):
    case = new_case(client, investigator)
    team, a, b = f"{API}/cases/{case['id']}/team", user_id("INVESTIGATOR"), user_id("INVESTIGATOR_B")
    add(client, investigator, case["id"], "INVESTIGATOR_B")
    assert code(client.delete(f"{team}/{a}", headers=investigator)) == "LAST_LEAD"
    assert code(client.patch(f"{team}/{a}", headers=investigator, json={"team_role": "MEMBER"})) == "LAST_LEAD"
    assert client.patch(f"{team}/{b}", headers=investigator, json={"team_role": "LEAD"}).status_code == 200
    assert client.delete(f"{team}/{a}", headers=investigator).status_code == 204       # hands over and leaves
    assert client.get(team, headers=investigator).status_code == 404
    assert [m["team_role"] for m in client.get(team, headers=investigator_b).json()] == ["LEAD"]


def test_team_changes_are_in_the_case_history(client, investigator):
    case = new_case(client, investigator)
    add(client, investigator, case["id"], "INVESTIGATOR_B")
    client.delete(f"{API}/cases/{case['id']}/team/{user_id('INVESTIGATOR_B')}", headers=investigator)
    entries = client.get(f"{API}/cases/{case['id']}/audit", headers=investigator).json()["entries"]
    assert {"TEAM_MEMBER_ADDED", "TEAM_MEMBER_REMOVED"} <= {e["action"] for e in entries}


def test_who_may_delete_a_file(client, investigator, investigator_b):
    case = new_case(client, investigator)
    add(client, investigator, case["id"], "INVESTIGATOR_B")
    leads_file = upload(client, investigator, case["id"], "name,ref\nOne Person,1\n", "a.csv")
    members_files = [upload(client, investigator_b, case["id"], f"name,ref\nPerson {w},1\n", f"{w}.csv")
                     for w in ("Two", "Three")]
    url = f"{API}/cases/{case['id']}/documents"
    r = client.delete(f"{url}/{leads_file['id']}", headers=investigator_b)
    assert r.status_code == 403 and code(r) == "NOT_YOUR_DOCUMENT"
    assert client.delete(f"{url}/{members_files[0]['id']}", headers=investigator_b).status_code == 204
    assert client.delete(f"{url}/{members_files[1]['id']}", headers=investigator).status_code == 204


# ==================================================== two people, one moment

def test_two_people_cannot_decide_the_same_item(client, investigator, investigator_b):
    """Ten items, each accepted by one person while the other rejects it."""
    case = new_case(client, investigator)
    add(client, investigator, case["id"], "INVESTIGATOR_B")
    doc = upload(client, investigator, case["id"],
                 "name,ref\n" + "".join(f"Race {w},1\n" for w in "ABCDEFGHIJ"))
    url = f"{API}/documents/{doc['id']}/extraction/candidates"
    ids = [c["id"] for c in client.get(f"{API}/documents/{doc['id']}/extraction",
                                       headers=investigator).json()["entities"]]
    assert len(ids) == 10
    people = [(TestClient(app), investigator, "accept"), (TestClient(app), investigator_b, "reject")]
    for cid in ids:
        start, got = threading.Barrier(2), []

        def decide(browser, headers, verdict):
            start.wait()
            got.append((browser.post(f"{url}/{cid}/{verdict}", headers=headers).status_code, verdict))

        threads = [threading.Thread(target=decide, args=p) for p in people]
        [t.start() for t in threads]
        [t.join() for t in threads]
        assert sorted(s for s, _ in got) == [200, 409], got
        with SessionLocal() as db:
            cand = db.get(EntityCandidate, cid)
            won = next(v for s, v in got if s == 200)
            assert cand.status == {"accept": "ACCEPTED", "reject": "REJECTED"}[won]
            records = db.scalar(select(func.count()).select_from(Evidence).where(
                Evidence.source_reference == f"candidate:{cid}"))
            assert records == (1 if won == "accept" else 0)


def test_the_same_person_confirmed_twice_at_once_stays_one_person(client, investigator, investigator_b):
    case = new_case(client, investigator)
    add(client, investigator, case["id"], "INVESTIGATOR_B")
    items = []  # the same person is named in two files
    for n in (1, 2):
        doc = upload(client, investigator, case["id"], f"name,ref\nSame Person,{n}\n", f"{n}.csv")
        found = client.get(f"{API}/documents/{doc['id']}/extraction", headers=investigator).json()["entities"]
        items += [(doc["id"], c["id"]) for c in found]
    assert len(items) == 2
    start, got = threading.Barrier(2), []

    def accept(headers, item):
        browser = TestClient(app)
        start.wait()
        got.append(browser.post(f"{API}/documents/{item[0]}/extraction/candidates/{item[1]}/accept",
                                headers=headers).status_code)

    threads = [threading.Thread(target=accept, args=a) for a in zip((investigator, investigator_b), items)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert got == [200, 200]
    with SessionLocal() as db:
        assert db.scalar(select(func.count()).select_from(Entity).where(
            Entity.case_id == case["id"], Entity.canonical_name == "Same Person")) == 1


# ================================================================== upgrade

def test_existing_cases_get_their_opener_as_lead(tmp_path):
    """Upgrading a database from before teams keeps every case reachable."""
    import os
    import sqlite3
    import subprocess
    import sys
    backend = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
    path = tmp_path / "old.db"
    env = {**os.environ, "DATABASE_URL": f"sqlite:///{path.as_posix()}"}

    def alembic(*args):
        p = subprocess.run([sys.executable, "-m", "alembic", *args], cwd=backend, env=env,
                           capture_output=True, text=True, timeout=60)
        assert p.returncode == 0, p.stderr[-600:]

    alembic("upgrade", "0005")
    with sqlite3.connect(path) as db:
        db.execute("DROP TABLE IF EXISTS case_member")
        db.execute("INSERT INTO user (id, name, email, role, is_active, must_change_password, created_at)"
                   " VALUES (7, 'Opener', 'o@x', 'INVESTIGATOR', 1, 0, '2025-01-01 00:00:00')")
        for number, demo in (("REAL-2025-001", 0), ("DEMO-2025-001", 1)):
            db.execute('INSERT INTO "case" (case_number, title, status, priority, is_synthetic,'
                       " created_by, created_at, updated_at, workflow_state) VALUES (?, 't', 'OPEN', 'LOW', ?, 7,"
                       " '2025-01-01 00:00:00', '2025-01-01 00:00:00', 'DRAFT')", (number, demo))
    db.close()
    alembic("upgrade", "head")
    with sqlite3.connect(path) as db:
        rows = db.execute('SELECT c.case_number, m.user_id, m.role FROM case_member m'
                          ' JOIN "case" c ON c.id = m.case_id').fetchall()
    db.close()
    assert rows == [("REAL-2025-001", 7, "LEAD")]


def test_membership_disappears_with_the_case(client, investigator):
    case = new_case(client, investigator)
    from sqlalchemy import text
    with SessionLocal() as db:
        db.execute(text('DELETE FROM "case" WHERE id = :i'), {"i": case["id"]})
        db.commit()
        assert db.scalar(select(func.count()).select_from(CaseMember).where(
            CaseMember.case_id == case["id"])) == 0
        assert db.scalar(select(func.count()).select_from(AuditLog).where(
            AuditLog.action == "CREATE_CASE", AuditLog.resource_id == str(case["id"]))) == 1
