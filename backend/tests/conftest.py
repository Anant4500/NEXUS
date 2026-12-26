"""
Shared fixtures.

The graph build reads the whole corpus off disk and runs extraction and
resolution, so it is built once per session and shared. Every test treats it as
read-only — a test that mutated it would silently change the others, and the
engine's own contract is that it never writes to the graph.

The role fixtures (`investigator`, `admin`, ...) are request headers for one
fixed user per role, each with a real session. The role is always read from
the database.
"""

import atexit
import os
import shutil
import subprocess
import sys
import tempfile

import pytest

# --- Isolation (before any app import) ------------------------------------
# The suite creates, edits and deletes cases, so it must never see real data.
# Every run gets its own throwaway folder for the database and uploads, and
# these values win over anything in backend/.env. To test against another
# database (e.g. PostgreSQL), set NEXUS_TEST_DATABASE_URL explicitly.
_TEST_DATA = tempfile.mkdtemp(prefix="nexus-tests-")


def _remove_test_data() -> None:
    try:
        from app.core.database import engine
        engine.dispose()
    except Exception:  # noqa: BLE001 — nothing to close
        pass
    shutil.rmtree(_TEST_DATA, ignore_errors=True)


atexit.register(_remove_test_data)

os.environ["DATA_DIR"] = _TEST_DATA
os.environ["DATABASE_URL"] = os.environ.get("NEXUS_TEST_DATABASE_URL", "")
os.environ["STORAGE_BACKEND"] = "local"
os.environ["STORAGE_ROOT"] = ""
# No test may reach a real language model.
os.environ["LLM_PROVIDER"] = ""
os.environ["GEMINI_API_KEY"] = ""

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
sys.path.insert(0, os.path.abspath(os.path.dirname(__file__)))

# The invented sample data is not part of the source code; a fresh copy makes it.
_DATA = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "data"))
if not os.path.isfile(os.path.join(_DATA, "raw", "firs.json")):
    subprocess.run([sys.executable, os.path.join(_DATA, "generator.py")], check=True, capture_output=True)

from app.graph.build import build_graph                # noqa: E402
from app.intelligence.contradiction_engine import ContradictionEngine  # noqa: E402
from auth_helpers import ROLE_IDENTITIES, headers_for  # noqa: E402


@pytest.fixture(autouse=True)
def _isolate_provider_and_settings():
    """Clear lru-cached settings/extraction-provider state around every test.

    `test_extraction._patch_llm` sets LLM_* env vars and clears get_settings
    for the LLM contract tests; without this, a later test in a *different*
    file (e.g. document processing) could inherit the stale LLM provider
    selection. Clearing both caches per test makes the suite order-
    independent. No assertions are weakened — this only resets process-level
    memoization.
    """
    from app.core.config import get_settings
    from app.services.entity_extraction import get_extraction_provider

    get_settings.cache_clear()
    get_extraction_provider.cache_clear()
    yield
    get_settings.cache_clear()
    get_extraction_provider.cache_clear()


@pytest.fixture(scope="session")
def _test_users():
    """Ensure the fixed users (one per role) exist."""
    from sqlalchemy import select

    from app.core.database import SessionLocal, db_ready, init_database
    from app.models import User

    assert db_ready() or init_database(), "the test database could not be created"
    db = SessionLocal()
    try:
        for label, ident in ROLE_IDENTITIES.items():
            user = db.scalars(select(User).where(
                User.email == ident["email"])).first()
            if user is None:
                db.add(User(email=ident["email"], name=f"Test {label.title()}",
                            role=ident["role"], officer_id=None))
            else:
                user.role = ident["role"]
                user.is_active = True
        db.commit()
    finally:
        db.close()


@pytest.fixture(scope="session")
def _client(_test_users):
    """One TestClient for the whole session; startup (DB init + seed) runs once."""
    from fastapi.testclient import TestClient

    from app.main import app
    with TestClient(app) as c:
        yield c


@pytest.fixture(scope="session", autouse=True)
def _seeded_database(_client):
    """Every run starts from a fresh database holding the demo cases.

    Some modules read the database directly instead of through client, so
    it must exist before the first test rather than on first request.
    """


@pytest.fixture(scope="session")
def client(_client):
    return _client


@pytest.fixture(scope="session")
def analyst(_test_users):
    return headers_for("ANALYST")


@pytest.fixture(scope="session")
def investigator(_test_users):
    return headers_for("INVESTIGATOR")


@pytest.fixture(scope="session")
def investigator_b(_test_users):
    """A second investigator (distinct identity, same role) for isolation tests."""
    return headers_for("INVESTIGATOR_B")


@pytest.fixture(scope="session")
def auth(investigator):
    """Alias for `investigator` — the primary non-admin test identity.

    Several test modules name the investigator headers `auth`; this keeps them
    working against the shared fixtures without local fixtures.
    """
    return investigator


@pytest.fixture(scope="session")
def supervisor(_test_users):
    return headers_for("SUPERVISOR")


@pytest.fixture(scope="session")
def admin(_test_users):
    return headers_for("ADMIN")


# ------------------------------------------------------------- graph fixtures
@pytest.fixture(scope="session")
def case_graph():
    return build_graph()


@pytest.fixture(scope="session")
def engine_result(case_graph):
    engine = ContradictionEngine(case_graph)
    return engine.run_all(), engine.skipped


@pytest.fixture(scope="session")
def findings(engine_result):
    return engine_result[0]


@pytest.fixture(scope="session")
def skipped(engine_result):
    return engine_result[1]


def by_type(findings, ctype):
    return [f for f in findings if f["type"] == ctype]
