"""0004 - database security baseline for hosted databases with a public data API.

Some hosted PostgreSQL services expose tables directly to browsers through
two client-facing roles, ``anon`` and ``authenticated``. Where those roles
exist, this revision closes that path: it enables row-level security on every
application table and revokes the roles' data privileges, so application data
is reachable only through the NEXUS backend.

Where the roles do not exist (SQLite, or an ordinary PostgreSQL server) there
is no such path and nothing to revoke, so the revision does nothing.
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None

_CLIENT_ROLES = ("anon", "authenticated")

_APPLICATION_TABLES = [
    "user",
    "case",
    "document",
    "entity",
    "relationship",
    "evidence",
    "location",
    "timeline_event",
    "hypothesis",
    "contradiction",
    "investigation_gap",
    "simulation",
    "audit_log",
    "document_extraction",
    "entity_candidate",
    "relationship_candidate",
    "entity_match_suggestion",
    "graph_finding",
    "investigation_hypothesis",
    "case_analysis_run",
    "case_processing_job",
    "document_processing_job",
    "evidence_claim",
    "case_snapshot",
]


def _has_client_roles() -> bool:
    bind = op.get_bind()
    if bind.dialect.name != "postgresql":
        return False
    found = bind.execute(
        sa.text("SELECT count(*) FROM pg_roles WHERE rolname IN ('anon', 'authenticated')")
    ).scalar()
    return found == len(_CLIENT_ROLES)


def upgrade() -> None:
    if not _has_client_roles():
        return
    for table in _APPLICATION_TABLES:
        op.execute(f'ALTER TABLE public."{table}" ENABLE ROW LEVEL SECURITY;')
        op.execute(
            f'REVOKE SELECT, INSERT, UPDATE, DELETE ON TABLE public."{table}" '
            "FROM anon, authenticated;")


def downgrade() -> None:
    if not _has_client_roles():
        return
    for table in _APPLICATION_TABLES:
        op.execute(
            f'GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE public."{table}" '
            "TO anon, authenticated;")
        op.execute(f'ALTER TABLE public."{table}" DISABLE ROW LEVEL SECURITY;')
