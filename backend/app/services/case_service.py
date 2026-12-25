"""Case business logic.

The router talks to this service; the service talks to the repository.
Keeping the three layers separate means later stages (document upload,
extraction hooks, analytics) can grow here without touching HTTP code.
"""

from __future__ import annotations

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..core.errors import ApiError
from ..models import Case, User
from ..repositories import case_repository as repo
from . import case_access, case_team
from ..schemas.v1 import (CaseDetail, CaseListItem, CrossCaseLink)


def list_cases_out(db: Session, only_ids: list[int] | None = None) -> list[CaseListItem]:
    """Case registry. ``only_ids=None`` means every case; otherwise only
    those, which is how cases stay invisible to people not on the team."""
    cases = repo.list_cases(db, only_ids)
    teams = case_team.leads_and_sizes(db, [c.id for c in cases])
    out = []
    for case in cases:
        leads, size = teams.get(case.id, ([], 0))
        out.append(CaseListItem(
            **{c.name: getattr(case, c.name) for c in case.__table__.columns},
            counts=repo.counts_for(case),
            latest_event_at=repo.latest_event_at(case),
            lead_names=leads, team_size=size,
        ))
    return out


def open_case(db: Session, *, case_number: str | None, title: str,
              description: str | None, status: str, priority: str, user: User) -> Case:
    """Create a case, choosing the number when none is given."""
    # Two people opening a case at the same moment can pick the same number;
    # the database refuses the second, which then takes the next one.
    for _ in range(1 if case_number else 10):
        number = case_number or repo.next_case_number(db)
        try:
            return repo.create_case(db, case_number=number, title=title,
                                    description=description, status=status,
                                    priority=priority, user=user)
        except IntegrityError:
            db.rollback()
    raise ApiError("CASE_EXISTS", f"Case number {number.upper()} is already taken.", 409)


def get_case_detail(db: Session, case_id: int, user: User) -> CaseDetail:
    """The caller must already have checked that ``user`` may see the case."""
    case = repo.get_case(db, case_id)
    leads, team_size = case_team.leads_and_sizes(db, [case_id]).get(case_id, ([], 0))

    degrees = repo.entity_degrees(case)
    key_entities = [
        {"id": e.id, "type": e.entity_type, "canonical_name": e.canonical_name,
         "aliases": (e.meta or {}).get("aliases", []),
         "connection_count": degrees.get(e.id, 0),
         "metadata": e.meta}
        for e in repo.entities(db, case)[:25]
    ]
    latest = [
        {"id": ev.id, "event_type": ev.event_type, "timestamp": ev.timestamp,
         "description": ev.description}
        for ev in reversed(repo.timeline_events(db, case)[:8])
    ]
    links = [CrossCaseLink(**{**l, "shared_count": len(l.get("shared_entities", []))})
             for l in repo.cross_case_links(
                 db, case, case_access.comparable_case_ids(db, case, user))]

    return CaseDetail(
        **{c.name: getattr(case, c.name) for c in case.__table__.columns},
        created_by_name=case.created_by_name,
        counts=repo.counts_for(case),
        my_access=case_access.my_access(db, case, user),
        lead_names=leads, team_size=team_size,
        key_entities=key_entities,
        cross_case_links=links,
        latest_events=latest,
    )
