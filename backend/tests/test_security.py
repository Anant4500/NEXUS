"""Attacks that once worked. Each test failed before the repair, and shows as
well that the same thing still works for somebody who is allowed to do it.
"""

from __future__ import annotations

import io
import json
import logging
import struct
import time
import uuid
import zlib
from concurrent.futures import ThreadPoolExecutor

import pytest
from sqlalchemy import select

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.core.errors import ApiError
from app.models import AuditLog, EntityCandidate, User
from app.security import sessions
from app.services import account_service, document_service
from app.services.document_processor import DocumentContent, ProcessingError, extract_content
from app.services.entity_extraction import ExtractionError, LLMExtractionProvider, RuleBasedExtractionProvider

API = "/api/v1"
GOOD = "Blue-Kettle-Rides-42"


@pytest.fixture(autouse=True)
def _fresh_limiter(monkeypatch):
    monkeypatch.setattr(sessions, "login_limiter", sessions.LoginLimiter())


@pytest.fixture()
def account():
    """An account with a password of its own."""
    with SessionLocal() as db:
        email = f"sec-{uuid.uuid4().hex[:10]}@agency.example"
        account_service.create_user(db, name="Sec Test", email=email, role="INVESTIGATOR", password=GOOD,
                                    must_change_password=False)
        return email


def new_case(client, headers) -> int:
    return client.post(f"{API}/cases", json={"title": "Security test"}, headers=headers).json()["id"]


def upload(client, headers, case: int, text: str, name: str = "a.txt"):
    return client.post(f"{API}/cases/{case}/documents", files={"file": (name, text.encode(), "text/plain")}, headers=headers)


# ------------------------------------------------------- other web pages

@pytest.mark.parametrize("origin", ["http://localhost:3000", "https://evil.example", "null"])
def test_another_web_page_cannot_read_answers(client, investigator, origin):
    """A page on another port of this computer counts as the same site, so the
    browser does send the sign-in cookie along."""
    token = investigator["Authorization"].split()[1]
    r = client.get(f"{API}/cases", headers={"Cookie": f"nexus_session={token}", "Origin": origin})
    assert "access-control-allow-origin" not in r.headers
    r = client.options(f"{API}/cases", headers={"Origin": origin, "Access-Control-Request-Method": "DELETE"})
    assert "access-control-allow-origin" not in r.headers


@pytest.mark.parametrize("site", ["same-site", "cross-site"])
def test_another_web_page_cannot_change_anything(client, investigator, site):
    token = investigator["Authorization"].split()[1]
    cookie = {"Cookie": f"nexus_session={token}"}
    case = new_case(client, investigator)
    r = client.post(f"{API}/cases/{case}/close", headers={**cookie, "Sec-Fetch-Site": site, "Origin": "http://localhost:3000"})
    assert r.status_code == 403 and r.json()["error"]["code"] == "OTHER_WEBSITE"
    assert client.get(f"{API}/cases/{case}/lifecycle", headers=investigator).json()["workflow_state"] != "CLOSED"
    # NEXUS itself, and programs, which do not send the header
    for own in ({"Sec-Fetch-Site": "same-origin"}, {}):
        assert client.post(f"{API}/cases/{case}/snapshots", json={}, headers={**cookie, **own}).status_code == 201
    # following a link into NEXUS is no change
    assert client.get(f"{API}/cases/{case}", headers={**cookie, "Sec-Fetch-Site": site}).status_code == 200


# ------------------------------------------------------- too much at once

def test_a_stranger_cannot_send_endless_data(client):
    for path in (f"{API}/auth/login", f"{API}/auth/signup"):
        r = client.post(path, content=b'{"email":"' + b"a" * 3_000_000 + b'"}', headers={"Content-Type": "application/json"})
        assert r.status_code == 413 and r.json()["error"]["code"] == "TOO_LARGE"
        assert r.headers["X-Content-Type-Options"] == "nosniff"


def test_the_length_does_not_have_to_be_told(client):
    given = 0

    def endless():
        nonlocal given
        for _ in range(400):
            given += 100_000
            yield b"a" * 100_000
    r = client.post(f"{API}/auth/login", content=endless(), headers={"Content-Type": "application/json"})
    assert r.status_code == 413


def test_only_uploads_may_be_large(client, investigator):
    case = new_case(client, investigator)
    most = get_settings().max_upload_mb * 1024 * 1024
    form = b'--b\r\nContent-Disposition: form-data; name="file"; filename="a.txt"\r\n\r\n%s\r\n--b--\r\n'
    kind = {"Content-Type": "multipart/form-data; boundary=b"}
    assert client.post(f"{API}/auth/login", content=form % (b"a" * 3_000_000), headers=kind).status_code == 413
    assert client.post(f"{API}/cases/{case}/documents", content=form % (b"a" * (most + 2_000_000)), headers=kind).status_code == 413
    # as before: a file just over the limit is explained, one below it is taken
    r = upload(client, investigator, case, "a" * (most + 10))
    assert r.status_code == 400 and r.json()["error"]["code"] == "DOCUMENT_TOO_LARGE"
    assert upload(client, investigator, case, "A note.\n" * 400_000).status_code == 201


# ------------------------------------------------------- guessing

def test_guessing_at_the_same_moment_does_not_help(client, account):
    def guess(n):
        return client.post(f"{API}/auth/login", json={"email": account, "password": f"wrong-guess-{n}"}).status_code
    with ThreadPoolExecutor(20) as pool:
        answers = list(pool.map(guess, range(20)))
    assert answers.count(401) == 5 and answers.count(429) == 15


def test_signing_in_clears_the_count(client, account):
    for _ in range(3):
        for _ in range(4):
            assert client.post(f"{API}/auth/login", json={"email": account, "password": "wrong-guess"}).status_code == 401
        assert client.post(f"{API}/auth/login", json={"email": account, "password": GOOD}).status_code == 200


def test_a_full_waiting_list_does_not_tell_who_has_an_account(client, account, monkeypatch):
    monkeypatch.setattr(account_service, "MAX_PENDING_REQUESTS", 0)
    answers = [client.post(f"{API}/auth/signup", json={"name": "Probe", "email": e, "password": GOOD}).status_code
               for e in (account, f"nobody-{uuid.uuid4().hex[:8]}@agency.example")]
    assert answers == [429, 429]


# ------------------------------------------------------- what errors tell

def test_a_typed_password_does_not_come_back(client):
    r = client.post(f"{API}/auth/login", json={"password": GOOD})
    assert r.status_code == 422 and GOOD not in r.text
    field = r.json()["error"]["details"]["fields"][0]
    assert field["loc"] == ["body", "email"] and field["msg"] == "Field required"


def test_a_wrong_value_is_explained_and_no_crash(client, investigator):
    r = client.post(f"{API}/cases", json={"title": "abc", "status": "NONSENSE"}, headers=investigator)
    assert r.status_code == 422 and "status must be one of" in r.text


def test_a_failed_analysis_keeps_the_reason_in_the_log(client, investigator, monkeypatch, caplog):
    from app.services.graph_intelligence import finding_service as graph
    from app.services.investigation_intelligence import finding_service as stage4

    def broken(*a, **k):
        raise RuntimeError("secret detail: SELECT * FROM user")
    monkeypatch.setattr(graph, "_all_findings", broken)
    monkeypatch.setattr(stage4, "_update_hypotheses", broken)
    monkeypatch.setattr(graph, "compute_graph_version", lambda *a: uuid.uuid4().hex[:16])
    monkeypatch.setattr(stage4, "compute_stage4_version", lambda *a: uuid.uuid4().hex[:16])
    demo = next(c["id"] for c in client.get(f"{API}/cases", headers=investigator).json() if c["case_number"] == "CASE-2026-001")
    monkeypatch.setattr(logging.getLogger("nexus"), "propagate", True)
    for path in ("graph/analyze", "investigation/analyze"):
        r = client.post(f"{API}/cases/{demo}/{path}", headers=investigator)
        assert r.status_code == 500 and "secret detail" not in r.text
    assert "secret detail" in caplog.text
    assert "secret detail" not in client.get(f"{API}/cases/{demo}/audit", headers=investigator).text
    with SessionLocal() as db:
        assert not [a for a in db.scalars(select(AuditLog).where(AuditLog.action.like("%ANALYSIS_FAILED")))
                    if "secret detail" in json.dumps(a.meta)]


def test_the_ai_reader_does_not_show_its_address(monkeypatch):
    import httpx
    monkeypatch.setenv("LLM_API_KEY", "test-key")
    monkeypatch.setenv("LLM_BASE_URL", "https://user:hidden-word@ai.internal/v1")
    get_settings.cache_clear()

    def post(url, **k):
        return httpx.Response(401, request=httpx.Request("POST", url))
    monkeypatch.setattr(httpx, "post", post)
    with pytest.raises(ExtractionError) as failed:
        LLMExtractionProvider().extract(DocumentContent(document_id=1, kind="txt", raw_text="x", lines=[(1, "x")]))
    assert "hidden-word" not in str(failed.value) and "ai.internal" not in str(failed.value)


def test_the_key_for_gemini_is_not_part_of_the_address(monkeypatch):
    import httpx
    from app.services.copilot.providers.gemini import GeminiProvider
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    get_settings.cache_clear()
    sent = {}

    def post(url, **k):
        sent.update(k, url=url)
        return httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": "fine"}]}}]}, request=httpx.Request("POST", url))
    monkeypatch.setattr(httpx, "post", post)
    monkeypatch.setattr(GeminiProvider, "_build_context", lambda *a: "text")
    assert GeminiProvider()._generate(None, None, None) == "fine"
    assert "test-key" not in sent["url"] + str(sent.get("params")) and sent["headers"]["x-goog-api-key"] == "test-key"


def test_a_request_id_from_outside_has_to_be_a_plain_one(client):
    for bad in ("a" * 65, "x y", "<script>", "a;b"):
        assert client.get(f"{API}/auth/options", headers={"X-Request-ID": bad}).headers["X-Request-ID"] != bad
    assert client.get(f"{API}/auth/options", headers={"X-Request-ID": "trace-abc.1_2"}).headers["X-Request-ID"] == "trace-abc.1_2"


# ------------------------------------------------------- a closed case

def test_a_closed_case_stays_as_it_is(client, investigator):
    case = new_case(client, investigator)
    doc = upload(client, investigator, case, "Mr. Ravi Kumar called 9000012345. He lives in Pune.\n").json()["id"]
    until = time.time() + 30
    while client.get(f"{API}/documents/{doc}/status", headers=investigator).json()["processing_status"] != "PROCESSED":
        assert time.time() < until
        time.sleep(0.1)
    items = client.get(f"{API}/documents/{doc}/extraction", headers=investigator).json()["entities"]
    at = f"{API}/documents/{doc}/extraction/candidates"
    assert client.post(f"{at}/{items[0]['id']}/accept", json={}, headers=investigator).status_code == 200
    assert client.post(f"{API}/cases/{case}/close", headers=investigator).status_code == 200

    tries = [client.post(f"{at}/{items[1]['id']}/{what}", json={}, headers=investigator) for what in ("accept", "reject", "defer")]
    tries += [client.delete(f"{API}/cases/{case}/documents/{doc}", headers=investigator),
              client.put(f"{API}/documents/{doc}/columns", json={"sheets": {"0": ["date"]}}, headers=investigator),
              client.post(f"{API}/cases/{case}/graph/analyze", headers=investigator)]
    assert [(r.status_code, r.json()["error"]["code"]) for r in tries] == [(409, "CASE_CLOSED")] * len(tries)
    bulk = client.post(f"{API}/cases/{case}/review/bulk", headers=investigator,
                       json={"category": "entity", "action": "confirm", "item_ids": [items[1]["id"]]}).json()
    assert bulk["applied"] == 0
    with SessionLocal() as db:
        assert db.get(EntityCandidate, items[1]["id"]).status == "PENDING"
    # reading goes on
    assert client.get(f"{API}/cases/{case}/documents/{doc}/download", headers=investigator).status_code == 200


# ------------------------------------------------------- hostile files

def picture(width: int, height: int) -> bytes:
    """A black and white PNG. Empty ones pack into a few kilobytes."""
    def part(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    packer = zlib.compressobj(9)
    row = b"\0" + b"\xff" * ((width + 7) // 8)
    body = b"".join(packer.compress(row) for _ in range(height)) + packer.flush()
    return (b"\x89PNG\r\n\x1a\n" + part(b"IHDR", struct.pack(">IIBBBBB", width, height, 1, 0, 0, 0, 0))
            + part(b"IDAT", body) + part(b"IEND", b""))


def empty_pdf(side: int, pages: int = 1) -> bytes:
    from pypdf import PdfWriter
    writer, out = PdfWriter(), io.BytesIO()
    for _ in range(pages):
        writer.add_blank_page(side, side)
    writer.write(out)
    return out.getvalue()


class Stored:
    id, column_choice, storage_path = 1, None, "x"

    def __init__(self, kind):
        self.file_type = kind


def read(monkeypatch, kind: str, data: bytes):
    from app.services import document_processor
    monkeypatch.setattr(document_processor, "_resolve_stream", lambda _key: io.BytesIO(data))
    return extract_content(Stored(kind))


def test_a_huge_picture_in_a_small_file_is_refused(monkeypatch):
    from app.pipeline import ocr
    monkeypatch.setattr(ocr, "capabilities", lambda: {"available": True, "languages": ["eng"]})
    monkeypatch.setattr(ocr, "_ocr_image", lambda *a: pytest.fail("the picture was unpacked"))
    with pytest.raises(ProcessingError, match="too large"):
        read(monkeypatch, "png", picture(1190, 120_000))


def test_only_the_kinds_of_pictures_that_are_allowed_are_opened(monkeypatch):
    """Pillow knows dozens of rare formats, with faults of their own."""
    from PIL import Image
    from app.pipeline import ocr
    monkeypatch.setattr(ocr, "capabilities", lambda: {"available": True, "languages": ["eng"]})
    monkeypatch.setattr(ocr, "_ocr_image", lambda img, langs, label: ocr.OcrResult(label, img.format, 1.0, langs, "x", True))
    made = {}
    for kind in ("PNG", "JPEG", "TIFF", "GIF", "BMP", "PPM"):
        out = io.BytesIO()
        Image.new("RGB", (30, 30)).save(out, kind)
        made[kind] = ocr.ocr_bytes(out.getvalue()).ok
    assert made == {"PNG": True, "JPEG": True, "TIFF": True, "GIF": False, "BMP": False, "PPM": False}


def test_a_page_as_large_as_a_wall_is_drawn_smaller():
    from PIL import Image
    from app.services.document_processor import _render_pdf_page
    wall = Image.open(io.BytesIO(_render_pdf_page(io.BytesIO(empty_pdf(14_400)), 1, 200)))
    assert wall.width * wall.height <= 32_500_000
    a4 = Image.open(io.BytesIO(_render_pdf_page(io.BytesIO(empty_pdf(842)), 1, 200)))
    assert abs(a4.width - 842 / 72 * 200) <= 2   # as sharp as before


def test_a_scan_with_endless_pages_is_refused(monkeypatch):
    from app.services import document_processor
    read_pages = []
    monkeypatch.setattr(document_processor, "_ocr_page", lambda stream, page, dpi: read_pages.append(page) or "Some words on a page.")
    with pytest.raises(ProcessingError, match="more than 300 scanned pages"):
        read(monkeypatch, "pdf", empty_pdf(200, 301))
    assert len(read_pages) == 300
    assert len(read(monkeypatch, "pdf", empty_pdf(200, 20)).pages) == 20


@pytest.mark.parametrize("word", ["a", "A", "Ab ", "called ", "Aa.", "Mr. Ab ", "Ab Ab Ltd ", "on 5/7/2026 at 10:30 Ab "])
def test_a_text_made_to_be_slow_is_read_in_time(word):
    text = (word * 60_000)[:60_000]
    began = time.perf_counter()
    RuleBasedExtractionProvider().extract(
        DocumentContent(document_id=1, kind="txt", raw_text=text, lines=[(1, text)]), {"person": ["Ravi Kumar"]})
    assert time.perf_counter() - began < 12


def test_names_and_links_are_still_found():
    lines = ["Ravi Kumar arrived in vehicle MH12AB1234.", "Ravi Kumar was seen at Pune on 5/7/2026 at 10:30.",
             "Money went to Shree Ganesh Traders and to Konkan Marine Services Pvt Ltd."]
    found = RuleBasedExtractionProvider().extract(DocumentContent(
        document_id=1, kind="txt", raw_text="\n".join(lines), lines=list(enumerate(lines, 1))), {"location": ["Pune"]})
    assert {("person", "Ravi Kumar"), ("vehicle", "MH12AB1234")} <= {(e.type, e.name) for e in found.entities}
    assert any("Shree Ganesh Traders" in e.name for e in found.entities)
    assert any(r.source_name == "Ravi Kumar" and r.target_name == "MH12AB1234" for r in found.relationships)
    assert [(c.subject_name, c.object_name) for c in found.claims] == [("Ravi Kumar", "Pune")]


# ------------------------------------------------------- the rules of access

def test_every_address_asks_who_is_there(client):
    """New addresses are public only when they are listed here."""
    import runpy
    from test_documents_are_true import ROOT
    import os
    ref = runpy.run_path(os.path.join(ROOT, "scripts", "write_reference.py"))
    public = {path for path, route in ref["_routes"](client.app) if ref["_who_may"](route.dependant) is None}
    assert public == {f"{API}/health", f"{API}/readyz", f"{API}/auth/login", f"{API}/auth/logout", f"{API}/auth/options",
                      f"{API}/auth/signup", "/{path:path}"}


def test_numbers_of_another_case_do_not_work_in_ones_own(client, investigator, investigator_b):
    mine, other = new_case(client, investigator), new_case(client, investigator_b)
    doc = upload(client, investigator, mine, "Mr. Ravi Kumar called 9000012345.\n").json()["id"]
    own = upload(client, investigator_b, other, "Mr. Mohan Patil called 9000054321.\n").json()["id"]
    with SessionLocal() as db:
        until = time.time() + 30
        while (item := db.scalar(select(EntityCandidate.id).where(EntityCandidate.document_id == doc))) is None:
            assert time.time() < until
            time.sleep(0.1)
            db.rollback()
    assert client.get(f"{API}/documents/{doc}", headers=investigator_b).status_code == 404
    assert client.get(f"{API}/cases/{other}/documents/{doc}/download", headers=investigator_b).status_code == 404
    assert client.post(f"{API}/documents/{own}/extraction/candidates/{item}/accept", json={}, headers=investigator_b).status_code == 404
    bulk = client.post(f"{API}/cases/{other}/review/bulk", headers=investigator_b,
                       json={"category": "entity", "action": "reject", "item_ids": [item]}).json()
    assert bulk["applied"] == 0
    with SessionLocal() as db:
        assert db.get(EntityCandidate, item).status == "PENDING"


def test_nobody_gives_themselves_a_role(client, investigator, account):
    me = client.get(f"{API}/auth/me", headers=investigator).json()
    assert client.patch(f"{API}/users/{me['id']}", json={"role": "ADMIN"}, headers=investigator).status_code == 403
    email = f"rise-{uuid.uuid4().hex[:8]}@agency.example"
    client.post(f"{API}/auth/signup", json={"name": "Riser", "email": email, "password": GOOD, "role": "ADMIN", "is_active": True})
    with SessionLocal() as db:
        user = db.scalar(select(User).where(User.email == email))
        assert (user.role, user.is_active) == ("INVESTIGATOR", False)
        db.delete(user)
        db.commit()
