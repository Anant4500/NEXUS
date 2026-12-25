"""0004 - database security baseline.

Establishes the defense-in-depth security baseline for NEXUS on Supabase PostgreSQL:
1. Enables Row Level Security (RLS) on all 24 NEXUS application tables in public schema.
2. Revokes direct SELECT, INSERT, UPDATE, DELETE privileges from the client-facing
   roles `anon` and `authenticated`.

Architecture:
- React frontend interacts with Supabase Auth for user authentication.
- Application data is accessed strictly through the FastAPI backend (/api/v1/*) via SQLAlchemy.
- Browser clients are blocked from directly querying or modifying application tables
  through the Supabase Data API (PostgREST).
- alembic_version is intentionally excluded from RLS to preserve migration tooling operation.
"""

from __future__ import annotations

from alembic import op

# revision identifiers, used by Alembic.
revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None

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


def upgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        for table in _APPLICATION_TABLES:
            # 1. Enable Row Level Security (defense-in-depth default-deny)
            op.execute(f'ALTER TABLE public."{table}" ENABLE ROW LEVEL SECURITY;')
            # 2. Revoke client data privileges
            op.execute(
                f'REVOKE SELECT, INSERT, UPDATE, DELETE ON TABLE public."{table}" FROM anon, authenticated;'
            )


def downgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        for table in _APPLICATION_TABLES:
            op.execute(
                f'GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE public."{table}" TO anon, authenticated;'
            )
            op.execute(f'ALTER TABLE public."{table}" DISABLE ROW LEVEL SECURITY;')
