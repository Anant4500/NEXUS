"""Comprehensive Supabase Storage Verification Script.
Tests Phases 14, 15, and 16 against running FastAPI server (http://127.0.0.1:8001).
"""

import hashlib
import json
import time
import urllib.error
import urllib.request
import sys
import os

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.core.storage import get_storage
from app.models import Case, Document, User
from tests.auth_helpers import ROLE_IDENTITIES, mint_supabase_token

API_BASE = "http://127.0.0.1:8001/api/v1"


def run_checks():
    settings = get_settings()
    storage = get_storage()
    print(f"Backend configured storage: {settings.storage_backend}")
    print(f"S3 Bucket: {settings.s3_bucket}")
    print(f"Storage implementation: {type(storage).__name__}")

    # Generate tokens
    inv_token = mint_supabase_token(ROLE_IDENTITIES["INVESTIGATOR"]["sub"])
    inv_b_token = mint_supabase_token(ROLE_IDENTITIES["INVESTIGATOR_B"]["sub"])
    analyst_token = mint_supabase_token(ROLE_IDENTITIES["ANALYST"]["sub"])

    print("\n--- PHASE 15: RBAC & Validation Checks ---")

    # 1. No JWT -> 401
    try:
        req = urllib.request.Request(f"{API_BASE}/cases/1/documents", data=b"", method="POST")
        urllib.request.urlopen(req)
        print("FAIL: No auth upload did not raise")
    except urllib.error.HTTPError as e:
        assert e.code == 401, f"Expected 401, got {e.code}"
        print(f"PASS: No auth returned {e.code}")

    # Helper for multipart post
    def upload_file(case_id, filename, content, mime_type, token):
        boundary = "----NexusFormBoundaryXYZ123"
        body = (
            f"--{boundary}\r\n"
            f'Content-Disposition: form-data; name="file"; filename="{filename}"\r\n'
            f"Content-Type: {mime_type}\r\n\r\n"
        ).encode("utf-8") + content + f"\r\n--{boundary}--\r\n".encode("utf-8")
        headers = {
            "Content-Type": f"multipart/form-data; boundary={boundary}",
        }
        if token:
            headers["Authorization"] = f"Bearer {token}"
        req = urllib.request.Request(f"{API_BASE}/cases/{case_id}/documents", data=body, headers=headers, method="POST")
        return urllib.request.urlopen(req)

    # 2. ANALYST upload -> 403
    try:
        upload_file(1, "analyst_forbidden.txt", b"analyst test", "text/plain", analyst_token)
        print("FAIL: Analyst upload succeeded but should be 403")
    except urllib.error.HTTPError as e:
        assert e.code == 403, f"Expected 403, got {e.code}"
        print(f"PASS: Analyst upload returned {e.code} (FORBIDDEN)")

    # 3. Unsupported format -> 400
    try:
        upload_file(1, "payload.exe", b"MZ...executable binary data", "application/octet-stream", inv_token)
        print("FAIL: Executable upload succeeded")
    except urllib.error.HTTPError as e:
        assert e.code == 400, f"Expected 400, got {e.code}"
        print(f"PASS: Unsupported extension returned {e.code} (DOCUMENT_UNSUPPORTED_TYPE)")

    # 4. Oversized file (> 10MB) -> 400
    try:
        large_bytes = b"0" * (11 * 1024 * 1024)
        upload_file(1, "large.txt", large_bytes, "text/plain", inv_token)
        print("FAIL: Oversized file succeeded")
    except urllib.error.HTTPError as e:
        assert e.code == 400, f"Expected 400, got {e.code}"
        print(f"PASS: Oversized file returned {e.code} (DOCUMENT_TOO_LARGE)")

    print("\n--- PHASE 14: Real File Upload & Supabase Storage Verification ---")
    ts = int(time.time())
    synthetic_content = (
        f"SYNTHETIC DEMONSTRATION EVIDENCE - CASE 1 - RUN {ts}\n"
        f"Location: Station Road, Pune\n"
        f"Subject observed: Suresh Yadav\n"
        f"Vehicle: MH09AB1234\n"
        f"Phone: 9000000955\n"
    ).encode("utf-8")
    expected_sha256 = hashlib.sha256(synthetic_content).hexdigest()
    expected_size = len(synthetic_content)
    test_filename = f"synthetic_evidence_{ts}.txt"

    # INVESTIGATOR uploads to Case 1
    resp = upload_file(1, test_filename, synthetic_content, "text/plain", inv_token)
    assert resp.status == 201, f"Expected 201, got {resp.status}"
    doc_json = json.loads(resp.read().decode("utf-8"))
    doc_id = doc_json["id"]
    print(f"PASS: Upload succeeded with 201 Created. Document ID: {doc_id}")

    # Inspect Database Record
    db = SessionLocal()
    doc_row = db.get(Document, doc_id)
    assert doc_row is not None, "Document row not found in database"
    assert doc_row.case_id == 1, f"Expected case_id 1, got {doc_row.case_id}"
    assert doc_row.filename == test_filename, f"Expected {test_filename}, got {doc_row.filename}"
    assert doc_row.sha256 == expected_sha256, f"Expected SHA {expected_sha256}, got {doc_row.sha256}"
    assert doc_row.file_size == expected_size, f"Expected size {expected_size}, got {doc_row.file_size}"
    assert doc_row.mime_type == "text/plain", f"Expected text/plain, got {doc_row.mime_type}"
    assert doc_row.storage_path.startswith(f"cases/1/documents/{doc_id}_"), f"Unexpected storage path: {doc_row.storage_path}"
    print(f"PASS: Database record verified (storage_path={doc_row.storage_path}, sha256={doc_row.sha256})")

    # Inspect Supabase Storage Object
    assert storage.exists(doc_row.storage_path), f"Object does not exist in Supabase Storage: {doc_row.storage_path}"
    stored_size = storage.size(doc_row.storage_path)
    assert stored_size == expected_size, f"Expected S3 size {expected_size}, got {stored_size}"
    downloaded_bytes = storage.open(doc_row.storage_path).read()
    assert downloaded_bytes == synthetic_content, "Downloaded S3 bytes do not match uploaded content"
    print(f"PASS: Supabase Storage object verified in bucket '{settings.s3_bucket}' (size={stored_size} bytes)")

    print("\n--- PHASE 11: Controlled Download & Case Authorization ---")
    # Authorized download
    dl_req = urllib.request.Request(f"{API_BASE}/cases/1/documents/{doc_id}/download", headers={"Authorization": f"Bearer {inv_token}"})
    with urllib.request.urlopen(dl_req) as dl_resp:
        assert dl_resp.status == 200
        dl_bytes = dl_resp.read()
        assert dl_bytes == synthetic_content
        print("PASS: Authorized download endpoint returned exact bytes")

    # Unauthenticated download -> 401
    try:
        urllib.request.urlopen(f"{API_BASE}/cases/1/documents/{doc_id}/download")
        print("FAIL: Unauthenticated download did not raise")
    except urllib.error.HTTPError as e:
        assert e.code == 401
        print("PASS: Unauthenticated download returned 401")

    print("\n--- PHASE 16: Worker Retrieval & Processing Verification ---")
    # Wait for document worker to process the document
    deadline = time.time() + 30
    last_status = None
    while time.time() < deadline:
        db.refresh(doc_row)
        last_status = doc_row.processing_status
        if last_status in ("PROCESSED", "FAILED"):
            break
        time.sleep(0.5)

    print(f"Document processing status: {last_status}")
    assert last_status == "PROCESSED", f"Expected PROCESSED, got {last_status} (error: {doc_row.processing_error})"
    print(f"PASS: Worker claimed and processed S3-stored document {doc_id} successfully")

    # Verify extracted content from S3 content
    from app.models.models import DocumentExtraction
    extraction = db.query(DocumentExtraction).filter_by(document_id=doc_id).first()
    assert extraction is not None, "Extraction row missing"
    assert extraction.raw_text is not None and "Suresh Yadav" in extraction.raw_text
    print(f"PASS: Document extraction generated: raw_text has {len(extraction.raw_text)} chars")

    # Clean up test object from Supabase Storage and DB
    storage.delete(doc_row.storage_path)
    assert not storage.exists(doc_row.storage_path)
    db.delete(doc_row)
    db.commit()
    print("PASS: Test artifacts safely cleaned up")
    db.close()

    print("\n=======================================================")
    print("ALL STORAGE INTEGRATION & VERIFICATION CHECKS PASSED!")
    print("=======================================================")


if __name__ == "__main__":
    run_checks()
