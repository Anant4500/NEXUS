"""Platform configuration.

All settings come from environment variables (or `backend/.env` in
development). Nothing sensitive is hardcoded: the Supabase keys and the
database credentials must be provided by the environment, and the
repository ships with `.env.example` as the template.

Authentication: NEXUS uses **Supabase Auth** for identity. The backend does
not store passwords or issue its own login tokens — it verifies the
Supabase-issued access token (a JWT) on each request, resolves the Supabase
user UUID to the NEXUS user, and applies NEXUS RBAC from the database.

Data: by default the database and every uploaded file live in one local
folder (``backend/local_data``). ``DATABASE_URL`` can point at a PostgreSQL
server and ``STORAGE_BACKEND=s3`` at any S3-compatible store instead. There
is no graph database: graph intelligence is computed in-process with
NetworkX over the relational data.
"""

from __future__ import annotations

import os
from functools import lru_cache

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# backend/.env — resolved from this file's location, not the CWD, so the
# settings are identical whether the app starts via run.py or pytest from
# the repository root.
_BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


class Settings(BaseSettings):
    """Application settings, read once per process."""

    model_config = SettingsConfigDict(
        env_file=os.path.join(_BACKEND_DIR, ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # -- application -----------------------------------------------------
    app_name: str = "NEXUS"
    app_version: str = "0.2.0"
    app_env: str = "development"          # development | staging | production

    # -- local data ----------------------------------------------------------
    # The one folder that holds everything NEXUS stores on this machine: the
    # database (nexus.db) and uploaded files (files/). Back this folder up
    # and you have backed up everything. Empty => backend/local_data.
    data_dir: str = ""

    # -- platform database ---------------------------------------------------
    # Empty => SQLite at <data_dir>/nexus.db. For PostgreSQL, set e.g.
    #   postgresql+psycopg://user:password@host:5432/nexus
    database_url: str = ""

    # -- Supabase project (login only; replaced by built-in login in step 3) --
    supabase_url: str = ""

    # -- Supabase Auth (token verification) ---------------------------------
    # NEXUS verifies Supabase-issued access tokens; it does not issue its own.
    #   * Asymmetric projects (RS256/ES256, the recommended default): the
    #     public keys are fetched from <SUPABASE_URL>/auth/v1/.well-known/
    #     jwks.json — no secret is needed here.
    #   * Legacy HS256 projects: set SUPABASE_JWT_SECRET to the project's JWT
    #     secret (Project Settings → JWT) so the backend can verify tokens
    #     locally. The algorithm is auto-detected from each token's header.
    supabase_jwt_secret: str = ""         # only required for HS256 (legacy) projects

    # -- LLM (prepared, not required) ---------------------------------------
    # Empty llm_provider => deterministic rule-based extraction only. When a
    # provider is configured (e.g. an OpenAI-compatible chat endpoint via
    # llm_base_url), extraction uses it behind the same validation contract.
    llm_provider: str = ""                # e.g. "openai", "anthropic", "local"
    llm_api_key: str = ""
    llm_model: str = ""
    llm_base_url: str = ""                # OpenAI-compatible API root (optional)

    # -- document processing (stage 2) ---------------------------------------
    storage_root: str = ""                # empty => <data_dir>/files
    max_upload_mb: int = 10               # upload size limit
    extraction_max_chars: int = 200_000   # cap for stored raw text
    extraction_max_rows: int = 2_000      # cap for stored CSV rows

    # -- storage backend (phase 1) --------------------------------------------
    # "local" (default: a folder on this machine) or "s3" (any S3-compatible
    # object store: MinIO, R2, AWS S3, ...). The application only ever sees
    # object keys — never a local path.
    storage_backend: str = "local"        # local | s3
    s3_endpoint_url: str = ""             # empty => the provider's default endpoint
    s3_bucket: str = "nexus-documents"
    s3_prefix: str = ""                   # key prefix inside the bucket
    s3_region: str = "ap-south-1"         # empty => provider default
    s3_access_key_id: str = ""
    s3_secret_access_key: str = ""

    # -- OCR (phase 1) ----------------------------------------------------------
    # OCR of scanned PDF pages / image uploads. Degrades honestly: when
    # tesseract (or the PDF rasterizer) is unavailable, a scanned page
    # fails with a clear message instead of silently producing nothing.
    ocr_enabled: bool = True
    ocr_dpi: int = 200

    # -- background document worker (phase 1) ----------------------------------
    # In development the worker runs inside the API process; in production
    # run it separately (`python -m app.workers.document_worker`) and set
    # WORKER_ENABLED=false on the API nodes if you want them pure web.
    worker_enabled: bool = True
    worker_poll_interval: float = 0.25    # seconds between empty-queue polls
    worker_batch_size: int = 5            # jobs claimed per poll
    worker_stuck_timeout_minutes: int = 15  # honest failure for a dead pipeline

    # -- security (phase 1) ------------------------------------------------------
    # Comma-separated allowed CORS origins. Empty in development => the
    # current permissive behaviour; in production an empty value means NO
    # cross-origin access (explicit origins must be listed).
    cors_origins: str = ""
    # When set, served as the Content-Security-Policy response header.
    security_csp: str = (
        "default-src 'self'; script-src 'self'; "
        "style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; "
        "font-src 'self' data:; connect-src 'self'; "
        "frame-ancestors 'none'; base-uri 'self'; form-action 'self'")

    # -- observability (phase 1) ---------------------------------------------------
    # "text" (default, human-readable) or "json" (one JSON object per line)
    log_format: str = "text"

    # -- copilot LLM provider (stage 5, optional) ---------------------------
    # Empty gemini_api_key => the copilot runs in fully deterministic mode
    # (offline, no LLM, and it says so in every answer). When configured, the
    # model writes the answer *prose* only: claims, citations and confidence
    # always come from the deterministic layer, the prompt is a bounded
    # context (never the database or graph), and every model output is
    # validated (citations ⊆ retrieved records, neutral language, no unknown
    # names) before it is served — any violation falls back honestly.
    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.0-flash"
    gemini_timeout_seconds: float = 20.0

    @model_validator(mode="after")
    def _local_defaults(self) -> "Settings":
        """Fill in the local paths. They are absolute, so the same data is
        used whichever folder the app is started from."""
        self.data_dir = os.path.abspath(
            self.data_dir or os.path.join(_BACKEND_DIR, "local_data"))
        if not self.database_url:
            path = os.path.join(self.data_dir, "nexus.db").replace("\\", "/")
            self.database_url = f"sqlite:///{path}"
        if not self.storage_root:
            self.storage_root = os.path.join(self.data_dir, "files")
        return self

    @property
    def supabase_auth_issuer(self) -> str:
        """The expected ``iss`` claim of a Supabase access token."""
        return self.supabase_url.rstrip("/") + "/auth/v1"

    @property
    def gemini_configured(self) -> bool:
        return bool(self.gemini_api_key)


@lru_cache
def get_settings() -> Settings:
    return Settings()
