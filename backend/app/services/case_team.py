"""The team working on a case: its lead or leads, and its members.

The person who opens a case leads it. A lead, a supervisor or an
administrator adds and removes people; anyone may leave. A case always keeps
at least one lead, so that somebody on it can manage it.
"""

from __future__ import annotations

from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from ..core.errors import ApiError, not_found
from ..models import Case, CaseMember, User
from ..security.rbac import CurrentUser
from .account_service import SYSTEM_EMAILS
from .auth_service import record_audit
from .case_access import LEAD, MEMBER, membership, require_manager

MAX_SUGGESTIONS = 20


def list_team(db: Session, case: Case) -> list[dict]:
    rows = db.scalars(
        select(CaseMember).where(CaseMember.case_id == case.id)
        .options(joinedload(CaseMember.user), joinedload(CaseMember.adder))).all()
    team = [{
        "user_id": m.user_id, "name": m.user.name, "email": m.user.email,
        "officer_id": m.user.officer_id, "account_role": m.user.role,
        "account_status": m.user.status, "team_role": m.role,
        "added_at": m.added_at, "added_by_name": m.adder.name if m.adder else None,
    } for m in rows]
    return sorted(team, key=lambda m: (m["team_role"] != LEAD, m["name"].lower()))


def leads_and_sizes(db: Session, case_ids: list[int]) -> dict[int, tuple[list[str], int]]:
    """case id -> (names of its leads, number of people), in one query."""
    out: dict[int, tuple[list[str], int]] = {}
    for case_id, role, name in db.execute(
            select(CaseMember.case_id, CaseMember.role, User.name)
            .join(User, User.id == CaseMember.user_id)
            .where(CaseMember.case_id.in_(case_ids)).order_by(User.name)):
        leads, size = out.get(case_id, ([], 0))
        out[case_id] = (leads + [name] if role == LEAD else leads, size + 1)
    return out


def people_to_add(db: Session, case: Case, current: CurrentUser, query: str) -> list[User]:
    """Active accounts that are not on the team yet, for the person picker."""
    require_manager(db, case, current)
    stmt = (select(User)
            .where(User.is_active.is_(True), User.email.not_in(SYSTEM_EMAILS),
                   User.id.not_in(select(CaseMember.user_id).where(CaseMember.case_id == case.id)))
            .order_by(User.name).limit(MAX_SUGGESTIONS))
    for word in query.split():
        like = f"%{word}%"
        stmt = stmt.where(or_(User.name.ilike(like), User.email.ilike(like),
                              User.officer_id.ilike(like)))
    return list(db.scalars(stmt))


def add_member(db: Session, case: Case, current: CurrentUser, user_id: int,
               role: str = MEMBER) -> None:
    require_manager(db, case, current)
    if case.is_synthetic:
        raise ApiError("DEMO_CASE", "Demonstration cases are open to everyone and have no team.", 409)
    user = db.get(User, user_id)
    if user is None or not user.is_active or user.email in SYSTEM_EMAILS:
        not_found("USER_NOT_FOUND", "This person does not have an active account.")
    _check_can_lead(user, role)
    db.add(CaseMember(case_id=case.id, user_id=user.id, role=role, added_by=current.user.id))
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise ApiError("ALREADY_ON_TEAM", "This person is already on the team.", 409) from exc
    _record(db, current, "TEAM_MEMBER_ADDED", case, user, {"team_role": role})


def change_role(db: Session, case: Case, current: CurrentUser, user_id: int, role: str) -> None:
    require_manager(db, case, current)
    member = _require_member(db, case, user_id)
    if member.role == role:
        return
    _check_can_lead(member.user, role)
    if member.role == LEAD:
        _keep_a_lead(db, case)
    member.role = role
    db.commit()
    _record(db, current, "TEAM_ROLE_CHANGED", case, member.user, {"team_role": role})


def remove_member(db: Session, case: Case, current: CurrentUser, user_id: int) -> None:
    leaving = user_id == current.user.id
    if not leaving:
        require_manager(db, case, current)
    member = _require_member(db, case, user_id)
    if member.role == LEAD:
        _keep_a_lead(db, case)
    user = member.user
    db.delete(member)
    db.commit()
    _record(db, current, "TEAM_MEMBER_LEFT" if leaving else "TEAM_MEMBER_REMOVED", case, user)


def _require_member(db: Session, case: Case, user_id: int) -> CaseMember:
    member = membership(db, case.id, user_id)
    if member is None:
        not_found("NOT_ON_TEAM", "This person is not on the team.")
    return member


def _check_can_lead(user: User, role: str) -> None:
    if role == LEAD and user.role == "ANALYST":
        raise ApiError("ANALYST_CANNOT_LEAD",
                       "Analysts can only read cases, so they cannot lead one.", 409)


def _keep_a_lead(db: Session, case: Case) -> None:
    leads = db.scalar(select(func.count()).select_from(CaseMember).where(
        CaseMember.case_id == case.id, CaseMember.role == LEAD))
    if leads <= 1:
        raise ApiError("LAST_LEAD", "A case needs a lead. Make someone else lead first.", 409)


def _record(db: Session, current: CurrentUser, action: str, case: Case, user: User,
            extra: dict | None = None) -> None:
    record_audit(db, current, action, "case", str(case.id),
                 {"case_id": case.id, "user_id": user.id, "name": user.name, **(extra or {})})
