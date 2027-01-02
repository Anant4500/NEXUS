"""The NEXUS server.

The API lives under ``/api/v1``. Every other address belongs to the web app:
its built files are sent from ``dist/``, and its pages (``/cases/4/graph``)
all get the same start page, because the browser draws them.
"""

from __future__ import annotations

import importlib.util
import os
import re

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, PlainTextResponse

from .api.v1 import api_router as v1_api_router
from .core import logging as nexus_logging
from .core.config import get_settings
from .core.database import db_ready, init_database
from .core.errors import register_error_handlers
from .core.guard import SizeLimit, from_another_website, refusal

# Phase 1: honour LOG_FORMAT=json for structured (shipper-friendly) logs.
nexus_logging.setup_logging(json_output=(get_settings().log_format == "json"))
_LOG = nexus_logging.get_logger("main")

# Repository root. `npm run build` puts the web app into <root>/dist.
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SPA_DIR = os.path.join(ROOT, "dist")

_PRODUCTION = get_settings().app_env == "production"

# The interactive API description is for developers, so the live site has none.
app = FastAPI(title="NEXUS", description="Investigation intelligence platform",
              version=get_settings().app_version,
              docs_url=None if _PRODUCTION else "/docs", redoc_url=None,
              openapi_url=None if _PRODUCTION else "/openapi.json")


def _cors_origins() -> list[str]:
    """Other websites that may use the API: those in CORS_ORIGINS, else none.

    The web app needs no entry, also not during development, where Vite
    passes its requests on. "*" is not accepted: together with the sign-in
    cookie it would let every page read the cases.
    """
    return [o for o in (x.strip() for x in get_settings().cors_origins.split(",")) if o and o != "*"]


# Added first, so it is the innermost: its refusals get the headers below too.
app.add_middleware(SizeLimit, upload_mb=get_settings().max_upload_mb)
app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins(),
    allow_credentials="production" not in get_settings().app_env,
    allow_methods=["*"],
    allow_headers=["*"],
)


def _security_headers_middleware():
    """Response headers: CSP, nosniff, frame denial, referrer policy, and no
    copies of case data in browser or proxy caches.

    HSTS is added only in production (it is meaningless — and annoying —
    over plain HTTP development).
    """
    settings = get_settings()
    csp = settings.content_security_policy

    async def middleware(request, call_next):
        if from_another_website(request, _cors_origins()):
            response = refusal(403, "OTHER_WEBSITE", "Another website tried to change something in NEXUS. That is not allowed.")
        else:
            response = await call_next(request)
        if csp:
            response.headers["Content-Security-Policy"] = csp
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        if request.url.path.startswith("/api/"):
            response.headers.setdefault("Cache-Control", "no-store")
            # other pages cannot show a scan of a case as a picture of theirs
            response.headers["Cross-Origin-Resource-Policy"] = "same-origin"
        if settings.app_env == "production":
            response.headers["Strict-Transport-Security"] = (
                "max-age=31536000; includeSubDomains")
        return response

    return middleware


app.middleware("http")(_security_headers_middleware())


def _request_id_middleware():
    """Correlation ids: honor an incoming X-Request-ID, else generate one.

    The id is stored in a context variable (attached to every nexus log
    record) and echoed back in the response header, so a client can
    follow a single request through the logs.
    """

    async def middleware(request, call_next):
        rid = request.headers.get("x-request-id") or ""
        if not re.fullmatch(r"[A-Za-z0-9._-]{1,64}", rid):  # it is written into the log
            rid = nexus_logging.new_request_id()
        token = nexus_logging.set_request_context(rid)
        try:
            response = await call_next(request)
            response.headers["X-Request-ID"] = rid
            return response
        finally:
            nexus_logging.request_id_ctx.reset(token)

    return middleware


app.middleware("http")(_request_id_middleware())

register_error_handlers(app)
app.include_router(v1_api_router)


# --------------------------------------------------------------- start and stop

def _add_first_admin() -> None:
    from .core.database import SessionLocal
    from .core.errors import ApiError
    from .services import account_service

    try:
        with SessionLocal() as db:
            if account_service.create_first_admin(db):
                _LOG.info("The first administrator was created. FIRST_ADMIN_PASSWORD is not needed any more.")
    except ApiError as exc:
        _LOG.error("The first administrator could not be created: %s", exc.message)


def _add_demo_cases() -> None:
    """The made-up demonstration cases. Each part does nothing when its case
    is already there."""
    from sqlalchemy import func, select

    from .core.database import SessionLocal
    from .models import Case
    from .seed import seed_if_empty
    from .services.demo_e2e import seed_demo_e2e
    from .services.demo_multiling import seed_demo_multiling

    # scripts/ is not a package, so this one is loaded by its path.
    spec = importlib.util.spec_from_file_location(
        "seed_stage4_demo", os.path.join(ROOT, "backend", "scripts", "seed_stage4_demo.py"))
    stage4 = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(stage4)

    with SessionLocal() as db:
        for name, add in (("first cases", seed_if_empty), ("empty case", stage4.seed_empty_case),
                          ("contradiction case", stage4.seed_contradiction_case),
                          ("multilingual case", seed_demo_multiling), ("end-to-end case", seed_demo_e2e)):
            before = db.scalar(select(func.count(Case.id)))
            add(db)
            if db.scalar(select(func.count(Case.id))) > before:
                _LOG.info("Demonstration data added: %s", name)


@app.on_event("startup")
def _startup():
    settings = get_settings()
    _LOG.info("Starting NEXUS %s (env=%s)", settings.app_version, settings.app_env)
    if init_database():
        _add_first_admin()
        try:
            if settings.demo_cases:
                _add_demo_cases()
        except Exception as exc:  # noqa: BLE001 — logged, not raised
            _LOG.warning("Demonstration data could not be added: %s", exc)
    else:
        _LOG.warning("Platform API will return 503 until the database is reachable.")

    # Phase 1: the background document-processing worker. In development
    # it lives with the API process; in production the same worker runs as
    # a separate process (`python -m app.workers.document_worker`) and the
    # API nodes can set WORKER_ENABLED=false.
    if db_ready():
        from .services import processing_worker

        if processing_worker.start_inprocess_worker() is not None:
            _LOG.info("Document worker active (in-process).")


@app.on_event("shutdown")
def _shutdown():
    # Phase 1: stop the in-process document worker cleanly.
    try:
        from .services import processing_worker

        processing_worker.stop_inprocess_worker()
    except Exception:  # pragma: no cover
        pass


# ------------------------------------------------------------------ the web app

@app.get("/{path:path}", include_in_schema=False)
def web_app(path: str):
    """A file of the built web app, or its start page.

    Files under ``assets/`` have a fingerprint in their name, so browsers may
    keep them for good. Everything else is asked for again each time, so that
    an update reaches everybody at once.
    """
    if path == "api" or path.startswith("api/"):
        raise HTTPException(404, "No such API endpoint")
    start_page = os.path.join(SPA_DIR, "index.html")
    if not os.path.isfile(start_page):
        return PlainTextResponse("The web app has not been built yet. Run: npm run build", status_code=503)
    file = os.path.normpath(os.path.join(SPA_DIR, path))
    if file.startswith(SPA_DIR + os.sep) and os.path.isfile(file):
        keep = path.startswith("assets/")
        return FileResponse(file, headers={
            "Cache-Control": "public, max-age=31536000, immutable" if keep else "no-cache"})
    if path.startswith("assets/"):
        # A page from before an update asks for a file that is gone. Sending
        # the start page instead would only give a confusing error.
        raise HTTPException(404, "Not found")
    return FileResponse(start_page, headers={"Cache-Control": "no-cache"})
