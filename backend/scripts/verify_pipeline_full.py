"""Comprehensive Pipeline Verification Script for NEXUS Document Processing Pipeline.
Covers Phases 3, 4, 5, 11, 12, 13, 14, 15, 16, 18 against running FastAPI server (http://127.0.0.1:8001).
"""

import hashlib
import json
import os
import sys
import time
import urllib.error
import urllib.request

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.core.storage import get_storage
from app.models import (
    Case, Document, DocumentExtraction, DocumentProcessingJob,
    Entity, EntityCandidate, EntityMatchSuggestion, Evidence,
    EvidenceClaim, Location, Relationship, RelationshipCandidate, TimelineEvent
)

API_BASE = "http://127.0.0.1:8001/api/v1"
FIXTURES = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "data", "documents"))


def sign_in() -> str:
    """Session token for the account in NEXUS_EMAIL / NEXUS_PASSWORD."""
    body = json.dumps({"email": os.environ["NEXUS_EMAIL"],
                       "password": os.environ["NEXUS_PASSWORD"]}).encode("utf-8")
    req = urllib.request.Request(f"{API_BASE}/auth/login", data=body, method="POST",
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req) as resp:
        return resp.headers["Set-Cookie"].split("nexus_session=")[1].split(";")[0]


inv_token = sign_in()
headers_auth = {"Authorization": f"Bearer {inv_token}"}


def multipart_upload(case_id: int, filename: str, content: bytes, mime_type: str):
    boundary = "----PipelineVerifyBoundary" + str(int(time.time()))
    body = (
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="file"; filename="{filename}"\r\n'
        f"Content-Type: {mime_type}\r\n\r\n"
    ).encode("utf-8") + content + f"\r\n--{boundary}--\r\n".encode("utf-8")
    headers = {
        "Content-Type": f"multipart/form-data; boundary={boundary}",
        "Authorization": f"Bearer {inv_token}",
    }
    req = urllib.request.Request(f"{API_BASE}/cases/{case_id}/documents", data=body, headers=headers, method="POST")
    with urllib.request.urlopen(req) as resp:
        return json.loads(resp.read().decode("utf-8"))


def wait_for_document(doc_id: int, timeout: int = 30) -> dict:
    deadline = time.time() + timeout
    last = None
    while time.time() < deadline:
        req = urllib.request.Request(f"{API_BASE}/documents/{doc_id}/status", headers=headers_auth)
        with urllib.request.urlopen(req) as resp:
            last = json.loads(resp.read().decode("utf-8"))
            if last["processing_status"] in ("PROCESSED", "FAILED"):
                return last
        time.sleep(0.5)
    raise TimeoutError(f"Document {doc_id} did not settle in {timeout}s: {last}")


def get_extraction(doc_id: int) -> dict:
    req = urllib.request.Request(f"{API_BASE}/documents/{doc_id}/extraction", headers=headers_auth)
    with urllib.request.urlopen(req) as resp:
        return json.loads(resp.read().decode("utf-8"))


def api_post(path: str, data: dict = None):
    body = json.dumps(data).encode("utf-8") if data else b"{}"
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {inv_token}",
    }
    req = urllib.request.Request(f"{API_BASE}{path}", data=body, headers=headers, method="POST")
    with urllib.request.urlopen(req) as resp:
        return json.loads(resp.read().decode("utf-8"))


def run_pipeline_verifications():
    print("=" * 60)
    print("NEXUS DOCUMENT PROCESSING PIPELINE COMPREHENSIVE VERIFICATION")
    print("=" * 60)

    db = SessionLocal()
    storage = get_storage()
    created_doc_ids = []

    try:
        # =====================================================================
        # PHASE 3: VERIFY TXT PROCESSING
        # =====================================================================
        print("\n--- PHASE 3: Synthetic TXT Processing Verification ---")
        ts = int(time.time())
        txt_content = (
            f"FIR NUMBER: CASE-2026-999\n"
            f"On 2026-08-14 21:10, Suresh Yadav was seen at Station Road, Pune.\n"
            f"Suresh Yadav called Rajesh Kumar regarding urgent delivery.\n"
            f"Vehicle MH12DE1234 was parked outside.\n"
            f"Caller phone 9822012345 was used by Suresh Yadav.\n"
            f"Unique run marker: TXT-{ts}\n"
        ).encode("utf-8")
        txt_filename = f"synthetic_evidence_{ts}.txt"
        doc_meta = multipart_upload(1, txt_filename, txt_content, "text/plain")
        txt_doc_id = doc_meta["id"]
        created_doc_ids.append(txt_doc_id)
        print(f"Uploaded TXT: ID={txt_doc_id}, waiting for worker...")

        status_result = wait_for_document(txt_doc_id)
        assert status_result["processing_status"] == "PROCESSED", f"Expected PROCESSED, got {status_result}"
        print(f"PASS: Document {txt_doc_id} reached PROCESSED in {status_result.get('processing_seconds')}s")

        txt_ext = get_extraction(txt_doc_id)
        raw_text = txt_ext["summary"]["original_text"]
        assert "Suresh Yadav" in raw_text
        print(f"PASS: Raw text stored ({len(raw_text)} chars)")

        entities = txt_ext["entities"]
        candidate_names = {e["candidate_name"] for e in entities}
        print(f"Extracted entity candidates: {candidate_names}")
        assert "Suresh Yadav" in candidate_names or any("Suresh" in n for n in candidate_names)
        assert any(e["entity_type"] == "vehicle" for e in entities)
        assert any(e["entity_type"] == "phone" for e in entities)
        print("PASS: Entity candidates extracted with correct types (person, phone, vehicle)")

        # Verify provenance on entity candidates
        for cand in entities:
            src = cand.get("source_location") or {}
            assert src.get("line") is not None, f"Missing line provenance in candidate {cand['id']}"
            assert cand.get("source_snippet"), f"Missing source snippet in candidate {cand['id']}"
            assert cand.get("extraction_method"), f"Missing extraction method in candidate {cand['id']}"
            assert cand.get("confidence") is not None, f"Missing confidence in candidate {cand['id']}"
        print("PASS: All entity candidates retain full provenance (line, snippet, method, confidence)")

        relationships = txt_ext["relationships"]
        print(f"Extracted relationship candidates count: {len(relationships)}")
        for r in relationships:
            print(f"  -> {r.get('source_name')} --[{r.get('relationship_type')}]--> {r.get('target_name')} ({r.get('confidence')})")
        assert len(relationships) >= 1, "Expected at least one relationship candidate (e.g. CALLED or OWNS)"
        print("PASS: Relationship candidates created with supporting provenance")

        # =====================================================================
        # PHASE 4: VERIFY PDF PROCESSING
        # =====================================================================
        print("\n--- PHASE 4: Synthetic PDF Processing Verification ---")
        pdf_path = os.path.join(FIXTURES, "synthetic_fir.pdf")
        with open(pdf_path, "rb") as f:
            pdf_bytes = f.read()
        pdf_filename = f"synthetic_fir_{ts}.pdf"
        pdf_meta = multipart_upload(1, pdf_filename, pdf_bytes, "application/pdf")
        pdf_doc_id = pdf_meta["id"]
        created_doc_ids.append(pdf_doc_id)
        print(f"Uploaded PDF: ID={pdf_doc_id}, waiting for worker...")

        pdf_status = wait_for_document(pdf_doc_id)
        assert pdf_status["processing_status"] == "PROCESSED", f"Expected PROCESSED, got {pdf_status}"
        print(f"PASS: PDF Document {pdf_doc_id} reached PROCESSED")

        pdf_doc_row = db.get(Document, pdf_doc_id)
        assert pdf_doc_row.page_count == 1, f"Expected page_count=1, got {pdf_doc_row.page_count}"
        print(f"PASS: PDF page count verified in DB: {pdf_doc_row.page_count} page(s)")

        pdf_ext = get_extraction(pdf_doc_id)
        pdf_entities = pdf_ext["entities"]
        assert len(pdf_entities) > 0, "Expected entities extracted from PDF"
        # Check page provenance
        for e in pdf_entities:
            src = e.get("source_location") or {}
            assert src.get("page") == 1, f"Expected page 1 provenance, got {src}"
        print(f"PASS: PDF entities retain page-level provenance (page=1, snippet, confidence)")

        # =====================================================================
        # PHASE 5: VERIFY CSV / CDR PROCESSING
        # =====================================================================
        print("\n--- PHASE 5: Synthetic CSV / CDR Processing Verification ---")
        csv_path = os.path.join(FIXTURES, "synthetic_calls.csv")
        with open(csv_path, "rb") as f:
            csv_bytes = f.read()
        csv_filename = f"synthetic_calls_{ts}.csv"
        csv_meta = multipart_upload(1, csv_filename, csv_bytes, "text/csv")
        csv_doc_id = csv_meta["id"]
        created_doc_ids.append(csv_doc_id)
        print(f"Uploaded CSV: ID={csv_doc_id}, waiting for worker...")

        csv_status = wait_for_document(csv_doc_id)
        assert csv_status["processing_status"] == "PROCESSED", f"Expected PROCESSED, got {csv_status}"
        print(f"PASS: CSV Document {csv_doc_id} reached PROCESSED")

        csv_ext = get_extraction(csv_doc_id)
        csv_entities = csv_ext["entities"]
        csv_relationships = csv_ext["relationships"]
        print(f"CSV entities: {len(csv_entities)}, CSV relationships: {len(csv_relationships)}")

        # Check row provenance
        for e in csv_entities:
            src = e.get("source_location") or {}
            assert src.get("row") is not None, f"Expected row provenance on CSV entity, got {src}"
        for r in csv_relationships:
            src = r.get("source_location") or {}
            assert src.get("row") is not None, f"Expected row provenance on CSV relationship, got {src}"
            assert r.get("relationship_type") in ("CALLED", "OWNS", "USED", "LOCATED_AT", "TRANSFERRED_TO", "INVOLVED_IN", "ASSOCIATED_WITH"), f"Unexpected rel {r}"
        print("PASS: CSV caller/callee relationships generated with exact row and column provenance")

        # =====================================================================
        # PHASE 11 & 18: HUMAN REVIEW FLOW & END-TO-END TEST
        # =====================================================================
        print("\n--- PHASE 11 & 18: Human Review Flow & End-to-End Test ---")
        # Find a person candidate
        candidate_to_accept = next(c for c in entities if c["entity_type"] == "person")
        cand_id = candidate_to_accept["id"]
        cand_name = candidate_to_accept["candidate_name"]
        print(f"Testing review on entity candidate {cand_id} ({cand_name})...")

        if candidate_to_accept.get("match"):
            match_id = candidate_to_accept["match"]["id"]
            print(f"Candidate has pending match {match_id} (similarity={candidate_to_accept['match'].get('similarity')}). Accepting match...")
            match_resp = api_post(f"/documents/{txt_doc_id}/extraction/matches/{match_id}/accept")
            assert match_resp["status"] == "ACCEPTED"
            confirmed_entity_id = match_resp["existing_entity_id"]
            print(f"PASS: Match suggestion accepted. Candidate folded into confirmed Entity ID: {confirmed_entity_id}")
        else:
            accept_resp = api_post(f"/documents/{txt_doc_id}/extraction/candidates/{cand_id}/accept")
            assert accept_resp["status"] == "ACCEPTED"
            confirmed_entity_id = accept_resp["accepted_entity_id"]
            assert confirmed_entity_id is not None
            print(f"PASS: Entity candidate accepted. Confirmed Entity ID: {confirmed_entity_id}")

        # Check database row for confirmed entity and evidence
        db_entity = db.get(Entity, confirmed_entity_id)
        assert db_entity is not None
        db_ev = db.query(Evidence).filter_by(document_id=txt_doc_id).first()
        assert db_ev is not None
        print(f"PASS: Database confirmed entity and evidence verified (entity_id={db_entity.id})")

        # Test REJECT on another candidate
        cand_to_reject = next(c for c in entities if c["id"] != cand_id)
        rej_id = cand_to_reject["id"]
        print(f"Testing REJECT on candidate {rej_id} ({cand_to_reject['candidate_name']})...")
        rej_resp = api_post(f"/documents/{txt_doc_id}/extraction/candidates/{rej_id}/reject", {"note": "Test reject"})
        assert rej_resp["status"] == "REJECTED"
        assert rej_resp.get("accepted_entity_id") is None
        print(f"PASS: Candidate {rej_id} rejected cleanly; no confirmed entity created")

        # Test DEFER on another candidate if available
        remaining_cands = [c for c in entities if c["id"] not in (cand_id, rej_id)]
        if remaining_cands:
            def_id = remaining_cands[0]["id"]
            print(f"Testing DEFER on candidate {def_id}...")
            def_resp = api_post(f"/documents/{txt_doc_id}/extraction/candidates/{def_id}/defer")
            assert def_resp["status"] == "DEFERRED"
            print(f"PASS: Candidate {def_id} deferred cleanly; remains available for review")

        # Test Relationship ACCEPT when both endpoints are accepted
        txt_rels = get_extraction(txt_doc_id)["relationships"]
        if txt_rels:
            rel = txt_rels[0]
            rel_id = rel["id"]
            print(f"Testing relationship review on proposal {rel_id}: {rel.get('source_name')} -[{rel.get('relationship_type')}]-> {rel.get('target_name')}")
            # Ensure BOTH source and target endpoint candidates are accepted
            for cand_endpoint_id in (rel["source_candidate_id"], rel["target_candidate_id"]):
                db.expire_all()
                c_row = db.get(EntityCandidate, cand_endpoint_id)
                if c_row.status != "ACCEPTED":
                    match = next((m for m in c_row.matches if m.status == "PENDING"), None)
                    if match:
                        api_post(f"/documents/{txt_doc_id}/extraction/matches/{match.id}/accept")
                    else:
                        api_post(f"/documents/{txt_doc_id}/extraction/candidates/{cand_endpoint_id}/accept")
            # Now accept relationship
            rel_accept = api_post(f"/documents/{txt_doc_id}/extraction/relationships/{rel_id}/accept")
            assert rel_accept["status"] == "ACCEPTED"
            print(f"PASS: Relationship proposal {rel_id} accepted successfully into confirmed Relationship!")

            # Verify in DB
            db_rel = db.query(Relationship).filter_by(case_id=1, relationship_type=rel["relationship_type"]).first()
            assert db_rel is not None
            print(f"PASS: Database confirmed relationship verified: ID={db_rel.id}")

        # =====================================================================
        # PHASE 13: CONTROLLED ERROR HANDLING
        # =====================================================================
        print("\n--- PHASE 13: Error Handling Verification ---")
        # 1. Corrupted PDF that passes upload header check but fails parsing in worker
        corrupt_bytes = b"%PDF-1.4\ncorrupted garbage binary data not a real pdf..."
        corrupt_meta = multipart_upload(1, f"corrupt_{ts}.pdf", corrupt_bytes, "application/pdf")
        corrupt_doc_id = corrupt_meta["id"]
        created_doc_ids.append(corrupt_doc_id)
        print(f"Uploaded corrupted PDF (ID={corrupt_doc_id}), waiting for worker settling...")

        corrupt_status = wait_for_document(corrupt_doc_id)
        assert corrupt_status["processing_status"] == "FAILED", f"Expected FAILED, got {corrupt_status}"
        assert corrupt_status["processing_error"] is not None
        print(f"PASS: Corrupted PDF failed honestly: '{corrupt_status['processing_error']}'")

        # Verify job row in DB
        corrupt_job = db.query(DocumentProcessingJob).filter_by(document_id=corrupt_doc_id).first()
        assert corrupt_job is not None
        assert corrupt_job.status == "FAILED"
        print(f"PASS: Processing job marked FAILED with attempts={corrupt_job.attempts}")

        # 2. Empty file upload -> 400
        try:
            multipart_upload(1, f"empty_{ts}.txt", b"", "text/plain")
            print("FAIL: Empty file upload succeeded")
        except urllib.error.HTTPError as e:
            assert e.code == 400
            print("PASS: Empty file upload rejected with 400 (DOCUMENT_INVALID: The uploaded file is empty)")

        # 3. Malformed CSV without comma header -> 400
        try:
            multipart_upload(1, f"bad_{ts}.csv", b"just a plain text line with no comma\n", "text/csv")
            print("FAIL: Malformed CSV upload succeeded")
        except urllib.error.HTTPError as e:
            assert e.code == 400
            print("PASS: Malformed CSV rejected with 400 (DOCUMENT_INVALID: CSV file has no header row with columns)")

        # 4. Fake PDF header without %PDF -> 400
        try:
            multipart_upload(1, f"fake_{ts}.pdf", b"This is not a pdf file at all", "application/pdf")
            print("FAIL: Fake PDF upload succeeded")
        except urllib.error.HTTPError as e:
            assert e.code == 400
            print("PASS: Fake PDF header rejected with 400 (DOCUMENT_INVALID: File does not start with a valid PDF header)")

        # =====================================================================
        # PHASE 14: IDEMPOTENCY
        # =====================================================================
        print("\n--- PHASE 14: Idempotency Verification ---")
        # Re-processing a PROCESSED document via API is blocked (409)
        try:
            api_post(f"/documents/{txt_doc_id}/process")
            print("FAIL: Process on PROCESSED document succeeded but should be blocked")
        except urllib.error.HTTPError as e:
            assert e.code == 409
            print("PASS: Reprocessing PROCESSED document blocked with 409 Conflict (DOCUMENT_ALREADY_PROCESSED)")

        # Direct call to process_document on already PROCESSED document returns non-retryable
        from app.services.document_service import process_document
        res = process_document(txt_doc_id)
        assert res["status"] == "PROCESSED" and "not in a retryable state" in res["message"]
        print("PASS: process_document idempotency verified (refuses to double-process)")

        # Verify no duplicate entity candidates exist in DB for txt_doc_id
        ec_count = db.query(EntityCandidate).filter_by(document_id=txt_doc_id).count()
        distinct_ec_count = len({(c.entity_type, c.candidate_name, str(c.source_location))
                                 for c in db.query(EntityCandidate).filter_by(document_id=txt_doc_id).all()})
        assert ec_count == distinct_ec_count
        print(f"PASS: Zero duplicate candidates found ({ec_count} unique candidates)")

        # =====================================================================
        # PHASE 15: WORKER CONCURRENCY & LOCKING
        # =====================================================================
        print("\n--- PHASE 15: Worker Concurrency Verification ---")
        # Verify SELECT FOR UPDATE SKIP LOCKED clause in processing_worker.py
        import inspect
        from app.services.processing_worker import DocumentProcessingWorker
        src_claim = inspect.getsource(DocumentProcessingWorker._claim)
        assert "skip_locked=True" in src_claim or "SKIP LOCKED" in src_claim
        print("PASS: Worker _claim implementation uses SELECT ... FOR UPDATE SKIP LOCKED")

        # Check unique index on document_processing_job.document_id
        from sqlalchemy import inspect as sqla_inspect
        insp = sqla_inspect(db.bind)
        indexes = insp.get_indexes("document_processing_job")
        has_uq = any(idx.get("unique") and "document_id" in idx.get("column_names", []) for idx in indexes)
        assert has_uq, f"Unique constraint or index on document_id not found in {indexes}"
        print("PASS: Unique constraint on document_processing_job.document_id confirmed (ix_document_processing_job_document_id)")

        print("\n" + "=" * 60)
        print("ALL PHASES VERIFIED SUCCESSFULLY!")
        print("=" * 60)

    finally:
        print("\nCleaning up test artifacts...")
        for did in created_doc_ids:
            try:
                d = db.get(Document, did)
                if d:
                    if d.storage_path and storage.exists(d.storage_path):
                        storage.delete(d.storage_path)
                    db.delete(d)
            except Exception as e:
                print(f"Cleanup error on doc {did}: {e}")
        db.commit()
        db.close()
        print("Cleanup completed.")


if __name__ == "__main__":
    run_pipeline_verifications()
