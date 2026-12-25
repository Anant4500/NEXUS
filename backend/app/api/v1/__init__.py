"""The v1 API surface.

Mounted onto the application in `app.main` ahead of the web app's pages.
"""

from __future__ import annotations

from fastapi import APIRouter

from . import (alerts, auth, case_workflow, copilot, cases, documents,
               graph_intelligence, health, investigation_intelligence,
               reports, search, team, users)


def create_api_router() -> APIRouter:
    api_router = APIRouter(prefix="/api/v1")
    api_router.include_router(health.router)
    api_router.include_router(auth.router)
    api_router.include_router(users.router)
    api_router.include_router(cases.router)
    api_router.include_router(team.router)
    api_router.include_router(reports.router)
    api_router.include_router(search.router)
    api_router.include_router(alerts.router)
    # Stage 2 document lifecycle (upload / status / processing / review).
    api_router.include_router(documents.router)
    # Stage 3 graph intelligence (case-scoped analysis routes).
    api_router.include_router(graph_intelligence.router)
    # Stage 4 investigation intelligence (case-scoped analysis routes).
    api_router.include_router(investigation_intelligence.router)
    # Stage 6 case workflow (one-call analysis orchestration for the
    # case workspace — reuses the Stage 3/4 engines, adds no new logic).
    api_router.include_router(case_workflow.router)
    api_router.include_router(copilot.router)
    return api_router


api_router = create_api_router()
