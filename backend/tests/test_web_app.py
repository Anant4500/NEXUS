"""The built web app as the server sends it, the numbers on its first pages, and
that the old analysis addresses are gone."""

from __future__ import annotations

import pytest

from app import main
from app.core.config import Settings, get_settings
from app.core.database import SessionLocal
from app.models import Case
from test_case_flow import API, Work
from test_reports import accept_everything


@pytest.fixture()
def built(monkeypatch, tmp_path):
    """A small built web app."""
    site = tmp_path / "dist"
    (site / "assets").mkdir(parents=True)
    (site / "index.html").write_text("<html>start page</html>", encoding="utf-8")
    (site / "theme.js").write_text("theme()", encoding="utf-8")
    (site / "assets" / "index-abc123.js").write_text("app()", encoding="utf-8")
    (tmp_path / "secret.txt").write_text("secret", encoding="utf-8")
    (tmp_path / "dist-old").mkdir()
    (tmp_path / "dist-old" / "x.txt").write_text("secret", encoding="utf-8")
    monkeypatch.setattr(main, "SPA_DIR", str(site))
    return site


def test_every_page_gets_the_start_page(client, built):
    for path in ("/", "/dashboard", "/cases/4/graph", "/login"):
        r = client.get(path)
        assert r.status_code == 200 and "start page" in r.text, path
        assert r.headers["cache-control"] == "no-cache"  # an update reaches everybody at once


def test_files_with_a_fingerprint_are_kept_by_the_browser(client, built):
    r = client.get("/assets/index-abc123.js")
    assert r.text == "app()" and "immutable" in r.headers["cache-control"]
    assert client.get("/theme.js").headers["cache-control"] == "no-cache"
    # a file from before an update is missing, and not suddenly the start page
    assert client.get("/assets/index-old.js").status_code == 404


@pytest.mark.parametrize("path", ["/../secret.txt", "/%2e%2e/secret.txt", "/..%2fsecret.txt", "/..%5csecret.txt",
                                  "/../dist-old/x.txt", "/..%2fdist-old%2fx.txt", "/assets/..%2f..%2fsecret.txt"])
def test_no_way_out_of_the_web_app(client, built, path):
    r = client.get(path)
    assert "secret" not in r.text


def test_without_a_built_web_app(client, monkeypatch, tmp_path):
    monkeypatch.setattr(main, "SPA_DIR", str(tmp_path / "nothing"))
    r = client.get("/dashboard")
    assert r.status_code == 503 and "npm run build" in r.text


def test_the_old_addresses_are_gone(client, admin):
    for method, path in (("GET", "stats"), ("GET", "graph"), ("GET", "contradictions"), ("GET", "report/overview.pdf"),
                         ("POST", "case/new"), ("POST", "case/upload"), ("POST", "reload"), ("POST", "query")):
        r = client.request(method, f"/api/{path}", headers=admin)
        assert r.status_code in (404, 405), (path, r.status_code)
    assert all(path.startswith("/api/v1/") for path in main.app.openapi()["paths"])


# -------------------------------------------------------------------- headers

def test_answers_with_case_data_are_not_kept_in_caches(client, investigator):
    assert client.get(f"{API}/cases", headers=investigator).headers["cache-control"] == "no-store"


def test_the_page_may_load_the_map_and_nothing_else_from_outside(client):
    csp = client.get(f"{API}/health").headers["content-security-policy"]
    parts = dict(p.strip().split(" ", 1) for p in csp.split(";"))
    assert "https://tile.openstreetmap.org" in parts["img-src"]
    assert parts["script-src"] == "'self'" and parts["connect-src"] == "'self'"


def test_the_map_can_come_from_elsewhere_or_be_switched_off(client, investigator, monkeypatch):
    own = Settings(map_tile_url="https://maps.agency.example:8443/{z}/{x}/{y}.png")
    assert "img-src https://maps.agency.example:8443 'self'" in own.content_security_policy
    none = Settings(map_tile_url="")
    assert none.content_security_policy == none.security_csp
    assert client.get(f"{API}/map", headers=investigator).json()["tile_url"].startswith("https://tile.openstreetmap.org/")
    monkeypatch.setenv("MAP_TILE_URL", "")
    get_settings.cache_clear()
    assert client.get(f"{API}/map", headers=investigator).json()["tile_url"] is None


# --------------------------------------------------------- numbers on the pages

def test_the_numbers_count_what_the_analysis_found(client, investigator):
    """The demonstration case with one conflict used to say "0 contradictions"."""
    with SessionLocal() as db:
        case_id = db.query(Case).filter(Case.case_number == "CASE-DEMO-END2END-01").one().id
    client.post(f"{API}/cases/{case_id}/analysis/run", headers=investigator)
    in_list = next(c for c in client.get(f"{API}/cases", headers=investigator).json() if c["id"] == case_id)["counts"]
    on_page = client.get(f"{API}/cases/{case_id}", headers=investigator).json()["counts"]
    in_report = client.get(f"{API}/cases/{case_id}/summary", headers=investigator).json()["counts"]
    found = client.get(f"{API}/cases/{case_id}/investigation/contradictions", headers=investigator).json()["current_findings"]
    assert len(found) == 1
    for counts in (in_list, on_page, in_report):
        assert counts["contradictions"] == 1 and counts["hypotheses"] == 2
    client.post(f"{API}/cases/{case_id}/investigation/findings/{found[0]['id']}/dismiss", headers=investigator, json={})
    assert client.get(f"{API}/cases/{case_id}", headers=investigator).json()["counts"]["contradictions"] == 0
    with SessionLocal() as db:
        from app.models import GraphFinding
        db.get(GraphFinding, found[0]["id"]).status = "ACTIVE"
        db.commit()


def test_a_second_analysis_replaces_the_first(client, investigator):
    """Every analysis keeps its results, so after two of them each finding is
    there twice, and hypotheses used to keep the score of the first."""
    work = Work(client, investigator, client.post(f"{API}/cases", headers=investigator, json={"title": "Twice"}).json()["id"])
    work.accept_all(work.upload("On 2026-06-12 18:30, Imran Sheikh was seen at Swargate.\n"
                                "On 2026-06-12 18:30, Imran Sheikh was seen at Katraj.\n"
                                "On 2026-07-20 09:00, Imran Sheikh was seen at Swargate.\n"
                                "On 2026-07-20 09:00, Imran Sheikh was seen at Katraj.\n"))
    inv, h = f"/cases/{work.case}/investigation", investigator
    person = next(e["id"] for e in work.get(f"/cases/{work.case}/entities") if e["canonical_name"] == "Imran Sheikh")
    assert client.post(f"{API}{inv}/hypotheses", headers=h, json={
        "title": "He was at Katraj", "involved_entity_ids": [person]}).status_code == 200

    def look():
        assert work.analyse().status_code == 200 and work.freshness == "up-to-date"
        hypotheses = work.get(f"{inv}/hypotheses")["hypotheses"]
        counts = work.get(f"/cases/{work.case}")["counts"]
        current = work.get(f"{inv}/contradictions")["current_findings"]
        gaps = work.get(f"{inv}/gaps")["current_findings"]
        assert counts["contradictions"] == len(current) == 2 and counts["gaps"] == len(gaps)
        assert counts["hypotheses"] == sum(not x["stale"] for x in hypotheses)
        for x in hypotheses:  # two for each of the two conflicts, and each knows its own
            if x["hypothesis_type"] == "GENERATED_CONTRADICTION":
                about = next(f for f in current if [f["id"]] == x["contradiction_ids"])
                assert about["supporting_evidence_ids"] == x["supporting_evidence_ids"]
                assert "- 1 detected contradiction(s)" in x["explanation"]
        assert sorted(sum((x["contradiction_ids"] for x in hypotheses), [])) == sorted([f["id"] for f in current] * 2)
        for row in work.get(f"{inv}/evidence-impact")["evidence_impacts"]:
            left = client.post(f"{API}{inv}/evidence/{row['evidence_id']}/simulate-impact", headers=h, json={}).json()
            assert len(set(left["affected_finding_titles"])) == len(left["affected_finding_titles"]) == len(
                row["referenced_by_findings"])
        answer = client.post(f"{API}/cases/{work.case}/copilot/ask", headers=h, json={"question": "Any contradictions?"}).json()
        assert sorted(c["id"] for c in answer["citations"] if (c["record"] or {}).get(
            "finding_type") == "CONTRADICTION") == sorted(f["id"] for f in current), answer
        return {x["id"]: x for x in hypotheses}

    first = look()
    assert not any(x["stale"] for x in first.values())
    texts = [(x["title"], x["description"]) for x in first.values() if x["hypothesis_type"] == "GENERATED_CONTRADICTION"]
    assert sorted(t.split(": ")[1] for t, _ in texts) == ["one of the records is wrong"] * 2 + ["two with the same name"] * 2
    assert sorted({t.split(", ", 1)[1][:18] for t, _ in texts}) == ["12 Jun 2026, 18:30", "20 Jul 2026, 09:00"]
    assert all("Swargate" in t and "Katraj" in t and "Imran Sheikh" in d for t, d in texts)
    own = next(i for i, x in first.items() if x["title"] == "He was at Katraj")
    decided = next(i for i, x in first.items() if x["hypothesis_type"] == "GENERATED_CONTRADICTION")
    client.post(f"{API}{inv}/hypotheses/{decided}/review", headers=h, json={"note": "asked him"})

    work.upload("Imran Sheikh called 9811122233.\n", "b.txt")
    accept_everything(work)  # also that he is the same person
    assert all(x["stale"] for x in work.get(f"{inv}/hypotheses")["hypotheses"])
    second = look()
    assert second.keys() >= first.keys() and not any(second[i]["stale"] for i in first)
    assert second[decided]["contradiction_ids"] != first[decided]["contradiction_ids"]
    assert (second[decided]["status"], second[decided]["review_note"]) == ("REVIEWED", "asked him")
    assert first[own]["score_components"]["supporting_relationships"] < second[own]["score_components"][
        "supporting_relationships"]

    # the conflicts go: what was built on it is kept, but no longer counts
    with SessionLocal() as db:
        from app.models import EvidenceClaim
        db.query(EvidenceClaim).filter(EvidenceClaim.case_id == work.case).delete()
        db.commit()
    assert work.analyse().status_code == 200
    third = {x["id"]: x for x in work.get(f"{inv}/hypotheses")["hypotheses"]}
    assert third[decided]["stale"] and not third[own]["stale"]
    counts = work.get(f"/cases/{work.case}")["counts"]
    assert counts["contradictions"] == 0
    assert counts["hypotheses"] == sum(not x["stale"] for x in third.values()) < len(third)


def test_the_overview_shows_what_matters_most_and_what_came_last(client, investigator):
    work = Work(client, investigator, client.post(f"{API}/cases", headers=investigator, json={"title": "Overview"}).json()["id"])
    rows = "".join(f"9822044117,98110000{n:02d},{n + 1:02d}/06/2026,10:00:00,60\n" for n in range(12))
    work.accept_all(work.upload("Calling No,Called No,Date,Time,Duration\n" + rows, "calls.csv"))
    page = client.get(f"{API}/cases/{work.case}", headers=investigator).json()
    assert page["key_entities"][0]["canonical_name"] == "9822044117"
    assert page["key_entities"][0]["connection_count"] == 12
    days = [e["timestamp"][:10] for e in page["latest_events"]]
    assert days == sorted(days, reverse=True) and days[0] == "2026-06-12"


def test_impact_says_what_the_evidence_is(client, investigator):
    work = Work(client, investigator, client.post(f"{API}/cases", headers=investigator, json={"title": "Impact"}).json()["id"])
    work.accept_all(work.upload("Name,Mobile\nRamesh Kumar,9822044117\n", "owners.csv"))
    rows = client.get(f"{API}/cases/{work.case}/investigation/evidence-impact", headers=investigator).json()["evidence_impacts"]
    assert {r["document"] for r in rows} == {"owners.csv"}
    assert any("Ramesh Kumar" in r["description"] for r in rows)
    assert any(r["impact_role"] == "Supports 1 link." for r in rows)
