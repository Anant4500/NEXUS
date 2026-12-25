"""Where a case stands: its workflow state.

    DRAFT                nothing accepted and nothing to review
    UPLOADING            files have arrived and wait to be read
    PROCESSING           files are being read
    REVIEW_REQUIRED      found items wait for a decision
    READY_FOR_ANALYSIS   there is accepted data that was not analysed yet
    ANALYZING            the analysis is running
    ANALYSIS_COMPLETE    the analysis covers all accepted data
    STALE                new files arrived after the analysis
    CLOSED               the case is closed

The state *describes* the case; it does not hold the team back. People upload
while others review, and may analyse what is accepted so far at any time. So
after every step the state is worked out again from what is in the case
(``case_processing.settle``), and only CLOSED is final.

``OPEN`` is not a workflow state. It belongs to ``Case.status``, which is
independent (OPEN / ACTIVE / ON_HOLD / ...).
"""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..core.errors import ApiError
from ..models import Case

DRAFT = "DRAFT"
UPLOADING = "UPLOADING"
PROCESSING = "PROCESSING"
REVIEW_REQUIRED = "REVIEW_REQUIRED"
READY_FOR_ANALYSIS = "READY_FOR_ANALYSIS"
ANALYZING = "ANALYZING"
ANALYSIS_COMPLETE = "ANALYSIS_COMPLETE"
STALE = "STALE"
CLOSED = "CLOSED"

ALL_STATES = (
    DRAFT, UPLOADING, PROCESSING, REVIEW_REQUIRED, READY_FOR_ANALYSIS,
    ANALYZING, ANALYSIS_COMPLETE, STALE, CLOSED,
)

# the usual order, for display
HAPPY_PATH = (
    DRAFT, UPLOADING, PROCESSING, REVIEW_REQUIRED, READY_FOR_ANALYSIS,
    ANALYZING, ANALYSIS_COMPLETE,
)


def allowed_next(state: str) -> tuple[str, ...]:
    """The states ``state`` may move to: any other, unless the case is closed."""
    return () if state == CLOSED else tuple(sorted(set(ALL_STATES) - {state}))


def read_state(db: Session, case: Case) -> str:
    """The stored state, straight from the database. A long session may hold
    an old copy of the case, and another worker may have moved it."""
    return db.execute(select(Case.workflow_state).where(Case.id == case.id)).scalar_one_or_none() \
        or case.workflow_state or DRAFT


def require_open(db: Session, case: Case) -> None:
    if read_state(db, case) == CLOSED:
        raise ApiError("CASE_CLOSED", "This case is closed.", 409)


def transition(db: Session, case: Case, dst: str, audit: bool = True) -> str:
    """Store a new state. Moving to the current state does nothing."""
    if dst not in ALL_STATES:
        raise ApiError("UNKNOWN_STATE", f"Unknown workflow state: {dst!r}", 409)
    src = read_state(db, case)
    if src == dst:
        case.workflow_state = dst
        return src
    if src == CLOSED:
        raise ApiError("CASE_CLOSED", "This case is closed.", 409)
    case.workflow_state = dst
    if audit:
        from .auth_service import record_audit
        record_audit(db, None, "CASE_STATE_TRANSITION", "case", str(case.id),
                     metadata={"from": src, "to": dst})
        db.commit()
    return dst
