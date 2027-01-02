"""Who may see and change a case. Every case route goes through this module.

Cases are need-to-know:

* a case is visible to its **team** (``case_member``), and to supervisors and
  administrators, who oversee every case;
* the seeded **demonstration cases** are visible to everyone signed in;
* anyone else gets **404**, exactly as if the case did not exist, so nobody
  can find out that a case is being worked on.

What someone may do in a case they can see follows from their account role
(analysts only read; enforced per route with ``require_roles``) and, for the
team and closing the case, from being its lead.
"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..core.errors import ApiError, not_found
from ..models import Case, CaseMember, Document, Entity, EntityCandidate, User
from ..security.rbac import CurrentUser

LEAD = "LEAD"
MEMBER = "MEMBER"
_OVERSIGHT = ("SUPERVISOR", "ADMIN")


# -------------------------------------------------------------- seeing a case

def membership(db: Session, case_id: int, user_id: int) -> CaseMember | None:
    return db.scalar(select(CaseMember).where(
        CaseMember.case_id == case_id, CaseMember.user_id == user_id))


def can_access_case(db: Session, case: Case, user: User) -> bool:
    return (user.role in _OVERSIGHT or case.is_synthetic
            or membership(db, case.id, user.id) is not None)


def require_case_access(db: Session, case_id: int, current: CurrentUser) -> Case:
    """The case, or 404 when it does not exist or the caller may not see it."""
    case = db.get(Case, case_id)
    if case is None or not can_access_case(db, case, current.user):
        not_found("CASE_NOT_FOUND", f"Case {case_id} does not exist.")
    return case


def require_document_access(db: Session, document_id: int, current: CurrentUser,
                            case_id: int | None = None) -> Document:
    """The document, or 404 when its case is not visible to the caller.

    Pass ``case_id`` when the route names the case too; a document from
    another case is then also a 404.
    """
    doc = db.get(Document, document_id)
    if (doc is None or (case_id is not None and doc.case_id != case_id)
            or not can_access_case(db, doc.case, current.user)):
        not_found("DOCUMENT_NOT_FOUND", f"No document with id {document_id}.")
    return doc


def require_entity(db: Session, case_id: int, entity_id: int, user_of_it: str) -> Entity:
    """The accepted entity of this case. ``user_of_it`` opens the sentence that
    says who needs an accepted one ("Analysis uses confirmed entities only").

    Items to review and accepted entities are numbered separately. An entity of
    another case is therefore simply not found, also when an item of this case
    happens to have the same number."""
    entity = db.get(Entity, entity_id)
    if entity is not None and entity.case_id == case_id:
        return entity
    item = db.get(EntityCandidate, entity_id) if entity is None else None
    if item is not None and item.case_id == case_id:
        raise ApiError("ENTITY_NOT_CONFIRMED",
                       f"Entity id {entity_id} is an extraction candidate "
                       f"(status {item.status}), not a confirmed entity. "
                       f"{user_of_it} uses confirmed entities only.", 400)
    not_found("ENTITY_NOT_FOUND", f"Entity {entity_id} not found in this case.")


def accessible_case_ids(db: Session, user: User) -> list[int] | None:
    """Ids of the cases a user may see; None means all of them."""
    if user.role in _OVERSIGHT:
        return None
    return list(db.scalars(select(Case.id).where(
        Case.is_synthetic.is_(True)
        | Case.id.in_(select(CaseMember.case_id).where(CaseMember.user_id == user.id)))))


# --------------------------------------------------- comparing with other cases

def comparable_case_ids(db: Session, case: Case, user: User | None = None) -> set[int]:
    """Cases whose data may be shown next to this one.

    With a ``user``: the cases that user may see. Without: only what the whole
    team may see, which is what stored results must be limited to, because
    every member reads them. Demonstration and real cases are never mixed.
    """
    if user is None and not case.is_synthetic:
        return {case.id}
    ids = set(db.scalars(select(Case.id).where(Case.is_synthetic == case.is_synthetic)))
    if user is not None:
        visible = accessible_case_ids(db, user)
        if visible is not None:
            ids &= set(visible)
    return ids | {case.id}


# ------------------------------------------------------------ leading a case

def can_manage(db: Session, case: Case, user: User) -> bool:
    """May change the team and close the case: its lead, or oversight."""
    if user.role in _OVERSIGHT:
        return True
    member = membership(db, case.id, user.id)
    return user.role != "ANALYST" and member is not None and member.role == LEAD


def require_manager(db: Session, case: Case, current: CurrentUser) -> None:
    if not can_manage(db, case, current.user):
        raise ApiError("NOT_CASE_LEAD",
                       "Only the case lead, a supervisor or an administrator can do this.", 403)


def can_delete_document(db: Session, doc: Document, user: User) -> bool:
    return doc.uploaded_by == user.id or can_manage(db, doc.case, user)


def my_access(db: Session, case: Case, user: User) -> dict:
    """What the signed-in user may do here, so the screens can match."""
    member = membership(db, case.id, user.id)
    return {
        "team_role": member.role if member else None,
        "can_edit": user.role != "ANALYST",
        "can_manage": can_manage(db, case, user),
    }
