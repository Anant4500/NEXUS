"""Global search API (see ``services.search_service``). Results come only from
cases the person may see."""

from __future__ import annotations

from collections import Counter
from typing import Any

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy.orm import Session

from ...security.rbac import CurrentUser, get_current_user
from ...services import case_access, search_service
from ...services.auth_service import record_audit
from .deps import get_db_checked

router = APIRouter(prefix="/search", tags=["search"])


class SearchResultItem(BaseModel):
    id: int
    # case | entity | candidate | document | relationship | evidence | finding | hypothesis | location
    result_type: str
    label: str
    sub: str | None = None
    case_id: int
    verification_status: str | None = None
    relevance: float
    url: str
    metadata: dict[str, Any] | None = None


class SearchResponse(BaseModel):
    query: str
    total: int
    results: list[SearchResultItem]
    counts_by_type: dict[str, int]


@router.get("", response_model=SearchResponse, summary="Search cases, people, numbers, files and findings")
def search(
    q: str = Query(..., min_length=1, max_length=200, description="What to look for"),
    case_id: int | None = Query(default=None, description="Look in one case only"),
    limit: int = Query(default=60, ge=1, le=200),
    db: Session = Depends(get_db_checked),
    current: CurrentUser = Depends(get_current_user),
) -> SearchResponse:
    if case_id is not None:
        case_access.require_case_access(db, case_id, current)
        case_ids = {case_id}
    else:
        case_ids = case_access.accessible_case_ids(db, current.user)
    hits = search_service.search(db, q, case_ids)
    record_audit(db, current, "GLOBAL_SEARCH", "search", None, {"query": q, "match_count": len(hits)})
    return SearchResponse(
        query=q.strip(), total=len(hits), counts_by_type=Counter(h.result_type for h in hits),
        results=[SearchResultItem(
            id=h.id, result_type=h.result_type, label=h.label, sub=h.sub or None, case_id=h.case_id,
            verification_status=h.status, relevance=h.relevance, url=h.url, metadata=h.metadata)
            for h in hits[:limit]])
