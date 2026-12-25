"""The team on a case.

    GET    /cases/{id}/team               who is on it
    GET    /cases/{id}/team/people        accounts that could be added (lead)
    POST   /cases/{id}/team               add someone (lead)
    PATCH  /cases/{id}/team/{user_id}     make lead or member (lead)
    DELETE /cases/{id}/team/{user_id}     remove someone (lead), or leave

"Lead" includes supervisors and administrators.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from ...schemas.v1 import PersonOut, TeamMemberIn, TeamMemberOut, TeamRoleIn
from ...security.rbac import CurrentUser, get_current_user, require_roles
from ...services import case_team
from ...services.case_access import require_case_access
from .deps import get_db_checked

router = APIRouter(prefix="/cases/{case_id}/team", tags=["case-team"])


@router.get("", response_model=list[TeamMemberOut], summary="Who is on the case")
def list_team(case_id: int, db: Session = Depends(get_db_checked),
              current: CurrentUser = Depends(get_current_user)):
    return case_team.list_team(db, require_case_access(db, case_id, current))


@router.get("/people", response_model=list[PersonOut], summary="People who could be added")
def people_to_add(case_id: int, q: str = Query(default="", max_length=100),
                  db: Session = Depends(get_db_checked),
                  current: CurrentUser = Depends(require_roles("INVESTIGATOR"))):
    case = require_case_access(db, case_id, current)
    return case_team.people_to_add(db, case, current, q)


@router.post("", response_model=list[TeamMemberOut], status_code=201, summary="Add someone")
def add_member(case_id: int, body: TeamMemberIn, db: Session = Depends(get_db_checked),
               current: CurrentUser = Depends(require_roles("INVESTIGATOR"))):
    case = require_case_access(db, case_id, current)
    case_team.add_member(db, case, current, body.user_id, body.team_role)
    return case_team.list_team(db, case)


@router.patch("/{user_id}", response_model=list[TeamMemberOut], summary="Make lead or member")
def change_role(case_id: int, user_id: int, body: TeamRoleIn,
                db: Session = Depends(get_db_checked),
                current: CurrentUser = Depends(require_roles("INVESTIGATOR"))):
    case = require_case_access(db, case_id, current)
    case_team.change_role(db, case, current, user_id, body.team_role)
    return case_team.list_team(db, case)


@router.delete("/{user_id}", status_code=204, summary="Remove someone, or leave")
def remove_member(case_id: int, user_id: int, db: Session = Depends(get_db_checked),
                  current: CurrentUser = Depends(get_current_user)) -> None:
    case = require_case_access(db, case_id, current)
    case_team.remove_member(db, case, current, user_id)
