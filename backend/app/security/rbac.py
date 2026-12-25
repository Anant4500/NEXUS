"""Role-based authorization for the v1 API.

Four roles, least privilege by default:

    ANALYST       reads the cases they are on; changes nothing
    INVESTIGATOR  opens cases and works on the cases they are on
    SUPERVISOR    also sees and manages every case
    ADMIN         also manages users

Which cases someone may see is decided in ``services.case_access``.

A request carries a session token (see ``sessions``). `get_current_user`
looks the session up on every request and reads the role from the database,
so nothing the client sends can grant a role, and switching an account off
takes effect at once. The `require_roles` factory enforces the role matrix
per route.
"""

from __future__ import annotations

from dataclasses import dataclass

from fastapi import Depends, Request
from sqlalchemy.orm import Session

from ..core.database import get_db, require_db
from ..core.errors import ApiError, forbidden, unauthenticated
from ..models import User
from .sessions import find_session, token_from_request

_ROLES = {"ANALYST", "INVESTIGATOR", "SUPERVISOR", "ADMIN"}

# Privilege ladder: a role can do what every lower role can do.
_LADDER = ["ANALYST", "INVESTIGATOR", "SUPERVISOR", "ADMIN"]


@dataclass
class CurrentUser:
    user: User
    session_id: int | None = None   # None for work done by the system


def get_signed_in_user(request: Request, db: Session = Depends(get_db)) -> CurrentUser:
    """Whoever is signed in, also with a temporary password. Only for the
    addresses needed to choose a password; all others use get_current_user."""
    require_db(db)
    session = find_session(db, token_from_request(request))
    if session is None or not session.user.is_active:
        unauthenticated()
    return CurrentUser(user=session.user, session_id=session.id)


def get_current_user(current: CurrentUser = Depends(get_signed_in_user)) -> CurrentUser:
    """The person making the request. A temporary password is known to the
    administrator too, so nothing can be done with it but replace it."""
    if current.user.must_change_password:
        raise ApiError("PASSWORD_CHANGE_REQUIRED",
                       "Choose a password of your own first.", 403)
    return current


def _meets(user_role: str, required: set[str]) -> bool:
    if not required:
        return True
    try:
        floor = _LADDER.index(user_role)
    except ValueError:
        return False
    return any(r in _ROLES and _LADDER.index(r) <= floor for r in required)


def require_roles(*roles: str):
    """Route dependency: allow if the caller's role is in `roles` (or higher)."""

    def _check(current: CurrentUser = Depends(get_current_user)) -> CurrentUser:
        if not _meets(current.user.role, set(roles)):
            forbidden(", ".join(sorted(roles)))
        return current

    return _check


def require_admin(current: CurrentUser = Depends(get_current_user)) -> CurrentUser:
    return require_roles("ADMIN")(current)


def require_supervisor(current: CurrentUser = Depends(get_current_user)) -> CurrentUser:
    return require_roles("SUPERVISOR")(current)
