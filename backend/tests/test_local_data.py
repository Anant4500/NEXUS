"""The local database and file store: NEXUS runs on one PC with no services.

These cover what SQLite does differently from a server database, each of
which would otherwise fail silently or only under load.
"""

from __future__ import annotations

import os
import subprocess
import sys
import threading
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import create_engine, inspect, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core import database
from app.core.config import Settings
from app.models import Case, Document, DocumentProcessingJob, Entity, User

BACKEND = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))


@pytest.fixture
def db(tmp_path, monkeypatch):
    """A session on a brand-new local database built by the app's own engine."""
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{(tmp_path / 'sub' / 't.db').as_posix()}")
    from app.core.config import get_settings
    get_settings.cache_clear()
    engine = database._engine()
    database.Base.metadata.create_all(engine)
    with Session(engine, expire_on_commit=False) as session:
        yield session
    engine.dispose()


def _case(db, number="LOC-2026-001") -> Case:
    case = Case(case_number=number, title="local")
    db.add(case)
    db.commit()
    return case


# ------------------------------------------------------------------ defaults

def test_everything_is_local_by_default(monkeypatch):
    for name in ("DATA_DIR", "DATABASE_URL", "STORAGE_ROOT", "STORAGE_BACKEND"):
        monkeypatch.delenv(name, raising=False)
    s = Settings(_env_file=None)
    assert s.data_dir == os.path.join(BACKEND, "local_data")
    assert s.database_url == "sqlite:///" + s.data_dir.replace("\\", "/") + "/nexus.db"
    assert s.storage_backend == "local"
    assert s.storage_root == os.path.join(s.data_dir, "files")


def test_paths_do_not_depend_on_the_start_folder(monkeypatch, tmp_path):
    for name in ("DATA_DIR", "DATABASE_URL", "STORAGE_ROOT"):
        monkeypatch.delenv(name, raising=False)
    before = Settings(_env_file=None).database_url
    monkeypatch.chdir(tmp_path)
    assert Settings(_env_file=None).database_url == before


def test_another_database_can_still_be_chosen(monkeypatch):
    url = "postgresql+psycopg://user:pw@db.example/nexus"
    monkeypatch.setenv("DATABASE_URL", url)
    assert Settings(_env_file=None).database_url == url


def test_the_test_suite_never_uses_the_real_database():
    real = os.path.join(BACKEND, "local_data").replace("\\", "/")
    assert real not in str(database.engine.url)


# ---------------------------------------------------------------- timestamps

def test_timestamps_come_back_as_utc(db):
    ist = timezone(timedelta(hours=5, minutes=30))
    case = _case(db)
    case.last_analysis_at = datetime(2026, 9, 1, 10, 0, tzinfo=ist)
    db.commit()
    db.expire_all()
    got = db.get(Case, case.id).last_analysis_at
    assert got.tzinfo is not None
    assert got == datetime(2026, 9, 1, 4, 30, tzinfo=timezone.utc)
    # the operation that used to crash document processing
    assert datetime.now(timezone.utc) - got > timedelta(0)


def test_timestamps_can_be_filtered(db):
    case = _case(db)
    case.last_analysis_at = datetime(2026, 9, 1, 4, 30, tzinfo=timezone.utc)
    db.commit()
    ist = timezone(timedelta(hours=5, minutes=30))
    same_moment = datetime(2026, 9, 1, 10, 0, tzinfo=ist)
    assert db.scalar(select(Case.id).where(Case.last_analysis_at == same_moment)) == case.id


# ------------------------------------------------------------ foreign keys

def test_deleting_a_document_removes_its_job(db):
    case = _case(db)
    doc = Document(case_id=case.id, filename="a.txt")
    db.add(doc)
    db.flush()
    db.add(DocumentProcessingJob(document_id=doc.id, case_id=case.id))
    db.commit()
    db.execute(text("DELETE FROM document WHERE id = :i"), {"i": doc.id})
    db.commit()
    assert db.execute(text("SELECT count(*) FROM document_processing_job")).scalar() == 0


def test_rows_cannot_point_at_a_missing_case(db):
    db.add(Entity(case_id=999, entity_type="person", canonical_name="Nobody"))
    with pytest.raises(IntegrityError):
        db.commit()
    db.rollback()


def test_ids_are_never_reused(db):
    first = _case(db, "LOC-2026-001").id
    db.execute(text('DELETE FROM "case"'))
    db.commit()
    assert _case(db, "LOC-2026-002").id > first


# --------------------------------------------------------------- concurrency

def test_many_people_can_write_at_once(db):
    """Eight writers, each saving repeatedly: nothing lost, no lock errors."""
    case = _case(db)
    engine, errors = db.get_bind(), []

    def work(n: int) -> None:
        try:
            for i in range(20):
                with Session(engine) as s:
                    s.scalars(select(Entity).where(Entity.case_id == case.id)).all()
                    s.add(Entity(case_id=case.id, entity_type="phone",
                                 canonical_name=f"{n}-{i}"))
                    s.commit()
        except Exception as exc:  # noqa: BLE001 — reported below
            errors.append(repr(exc))

    threads = [threading.Thread(target=work, args=(n,)) for n in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert errors == []
    assert db.execute(text("SELECT count(*) FROM entity")).scalar() == 160


# ---------------------------------------------------------------- migrations

def test_new_install_reaches_the_latest_schema(tmp_path):
    """`alembic upgrade head` on an empty file builds the full schema, and
    running it again changes nothing."""
    url = f"sqlite:///{(tmp_path / 'fresh.db').as_posix()}"
    env = {**os.environ, "DATABASE_URL": url}
    for _ in range(2):
        proc = subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"],
                              cwd=BACKEND, env=env, capture_output=True, text=True,
                              timeout=60)
        assert proc.returncode == 0, proc.stderr[-800:]
    engine = create_engine(url)
    try:
        tables = set(inspect(engine).get_table_names())
        assert set(database.Base.metadata.tables) <= tables
        with engine.connect() as conn:
            assert conn.execute(text("SELECT version_num FROM alembic_version")).scalar() == "0005"
        columns = {c["name"] for c in inspect(engine).get_columns("user")}
        assert "password_hash" in columns and "supabase_id" not in columns
    finally:
        engine.dispose()


def test_two_accounts_cannot_share_an_email(db):
    db.add_all([User(email="same@nexus.local", name="A"),
                User(email="same@nexus.local", name="B")])
    with pytest.raises(IntegrityError):
        db.commit()
    db.rollback()


def test_demo_places_are_linked_as_places(client):
    """A vehicle seen at a place must be linked to that place. The demo data
    once used the place's row number as an entity id, linking to a person."""
    from sqlalchemy.orm import aliased
    from app.core.database import SessionLocal
    from app.models import Relationship
    target = aliased(Entity)
    with SessionLocal() as s:
        kinds = s.scalars(select(target.entity_type).join(Relationship, Relationship.target_entity_id == target.id)
                          .join(Case, Case.id == Relationship.case_id)
                          .where(Relationship.relationship_type == "LOCATED_AT",
                                 Case.case_number.in_(["CASE-2026-001", "CASE-2026-002", "CASE-2026-003"]))).all()
    assert kinds == ["location"] * 4
