"""User accounts: requests, approval, roles and passwords.

NEXUS will be reachable from the internet, so nobody gets in by registering
alone: a sign-up is only a request, and an administrator approves it and
chooses the role. The very first administrator is created on the server with
``python -m app.manage create-admin`` — never by whoever signs up first.
"""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..core.config import get_settings
from ..core.errors import ApiError, not_found
from ..models import User
from ..security import passwords, sessions
from ..security.rbac import CurrentUser
from .auth_service import record_audit

# Stops a flood of fake requests from burying the real ones.
MAX_PENDING_REQUESTS = 100

# Owns the seeded demonstration cases. It has no password, so nobody can
# sign in as it, and it is not a person to list or manage.
SYSTEM_EMAILS = ("synthetic-data@nexus.local",)


def normalize_email(email: str) -> str:
    return email.strip().lower()


def find_by_email(db: Session, email: str) -> User | None:
    return db.scalar(select(User).where(
        func.lower(User.email) == normalize_email(email)))


def _now() -> datetime:
    return datetime.now(timezone.utc)


# ------------------------------------------------------------------- sign in

def sign_in(db: Session, email: str, password: str) -> tuple[User, str]:
    """Check the credentials and start a session: (user, session token)."""
    email = normalize_email(email)
    sessions.login_limiter.check(email)
    user = find_by_email(db, email)
    if not passwords.verify_password(password, user.password_hash if user else None):
        sessions.login_limiter.failed(email)
        record_audit(db, None, "LOGIN_FAILED", "user",
                     str(user.id) if user else None, {"email": email[:255]})
        raise ApiError("INVALID_CREDENTIALS", "Wrong email or password.", 401)
    sessions.login_limiter.succeeded(email)
    # Only someone who knows the password is told about the account's state.
    if user.status == "PENDING":
        raise ApiError("ACCOUNT_PENDING",
                       "Your account is waiting for an administrator to approve it.", 403)
    if user.status != "ACTIVE":
        raise ApiError("ACCOUNT_DISABLED",
                       "This account has been switched off. Contact an administrator.", 403)
    token = sessions.create_session(db, user)
    user.last_login_at = _now()
    db.commit()
    record_audit(db, CurrentUser(user=user), "LOGIN", "user", str(user.id))
    return user, token


def change_password(db: Session, current: CurrentUser, old: str, new: str) -> None:
    user = current.user
    sessions.login_limiter.check(user.email)
    if not passwords.verify_password(old, user.password_hash):
        sessions.login_limiter.failed(user.email)
        raise ApiError("WRONG_PASSWORD", "The current password is not correct.", 400)
    if old == new:
        raise ApiError("WEAK_PASSWORD", "Choose a password you are not already using.", 422)
    passwords.check_new_password(new, user.email)
    user.password_hash = passwords.hash_password(new)
    user.must_change_password = False
    # Anyone else signed in with the old password is signed out.
    sessions.end_sessions(db, user.id, keep=current.session_id)
    db.commit()
    sessions.login_limiter.succeeded(user.email)
    record_audit(db, current, "PASSWORD_CHANGED", "user", str(user.id))


# ------------------------------------------------------------------ requests

def request_account(db: Session, *, name: str, email: str, password: str) -> None:
    """Record a request to join.

    Behaves the same when the email is already registered, so that the public
    form cannot be used to find out who has an account.
    """
    passwords.check_new_password(password, email)
    password_hash = passwords.hash_password(password)
    if find_by_email(db, email) is not None:
        return
    pending = db.scalar(select(func.count()).select_from(User).where(
        User.is_active.is_(False), User.approved_at.is_(None)))
    if pending >= MAX_PENDING_REQUESTS:
        raise ApiError("TOO_MANY_REQUESTS",
                       "Too many requests are waiting for approval. Try again later.", 429)
    user = User(name=name.strip(), email=normalize_email(email),
                password_hash=password_hash, role="INVESTIGATOR", is_active=False)
    db.add(user)
    db.commit()
    record_audit(db, None, "ACCOUNT_REQUESTED", "user", str(user.id),
                 {"email": user.email})


# ------------------------------------------------------------ administration

def list_users(db: Session) -> list[User]:
    return list(db.scalars(select(User).where(User.email.not_in(SYSTEM_EMAILS))
                           .order_by(User.name, User.id)))


def get_user(db: Session, user_id: int) -> User:
    user = db.get(User, user_id)
    if user is None or user.email in SYSTEM_EMAILS:
        not_found("USER_NOT_FOUND", "No user with this id.")
    return user


def create_user(db: Session, *, name: str, email: str, role: str,
                officer_id: str | None = None, password: str | None = None,
                must_change_password: bool = True) -> tuple[User, str]:
    """Create an approved account. Returns the user and its password."""
    if find_by_email(db, email) is not None:
        raise ApiError("EMAIL_TAKEN", "An account with this email already exists.", 409)
    if password is None:
        password = passwords.generate_password()
    else:
        passwords.check_new_password(password, email)
    user = User(name=name.strip(), email=normalize_email(email), role=role,
                officer_id=officer_id or None, is_active=True, approved_at=_now(),
                password_hash=passwords.hash_password(password),
                must_change_password=must_change_password)
    db.add(user)
    _commit_unique(db)
    return user, password


def create_first_admin(db: Session) -> bool:
    """The administrator from the settings, if there is none at all yet.

    Whoever has the settings of the server decides, never a visitor. The
    password stands in the settings, so it only opens the page for choosing
    a new one.
    """
    settings = get_settings()
    if not settings.first_admin_email or not settings.first_admin_password:
        return False
    if db.scalar(select(func.count()).select_from(User).where(User.role == "ADMIN")):
        return False
    create_user(db, name="Administrator", email=settings.first_admin_email, role="ADMIN",
                password=settings.first_admin_password, must_change_password=True)
    return True


def set_password(db: Session, user: User, password: str | None = None,
                 must_change_password: bool = True) -> str:
    """Give a user a new password and sign them out everywhere."""
    if password is None:
        password = passwords.generate_password()
    else:
        passwords.check_new_password(password, user.email)
    user.password_hash = passwords.hash_password(password)
    user.must_change_password = must_change_password
    sessions.end_sessions(db, user.id)
    db.commit()
    sessions.login_limiter.succeeded(user.email)
    return password


def update_user(db: Session, user: User, current: CurrentUser, changes: dict) -> User:
    """Apply an administrator's changes: name, officer id, role, active."""
    if user.id == current.user.id and {"role", "is_active"} & changes.keys():
        # Also guarantees that at least one administrator always remains.
        raise ApiError("CANNOT_CHANGE_SELF",
                       "You cannot change your own role or switch off your own account. "
                       "Ask another administrator.", 409)
    before = {key: getattr(user, key) for key in changes}
    was_pending = user.status == "PENDING"
    for key, value in changes.items():
        setattr(user, key, value)
    if changes.get("is_active") and user.approved_at is None:
        user.approved_at = _now()
    if changes.get("is_active") is False:
        sessions.end_sessions(db, user.id)
    _commit_unique(db)
    action = "ACCOUNT_APPROVED" if was_pending and user.is_active else "ACCOUNT_UPDATED"
    record_audit(db, current, action, "user", str(user.id),
                 {"before": before, "after": changes})
    return user


def reject_request(db: Session, user: User, current: CurrentUser) -> None:
    """Delete a request that was never approved. Real accounts are switched
    off instead, because their name is part of the case history."""
    if user.status != "PENDING":
        raise ApiError("NOT_PENDING",
                       "Only a waiting request can be removed. Switch the account off instead.", 409)
    user_id, email = user.id, user.email
    db.delete(user)
    db.commit()
    record_audit(db, current, "ACCOUNT_REJECTED", "user", str(user_id), {"email": email})


def _commit_unique(db: Session) -> None:
    from sqlalchemy.exc import IntegrityError
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise ApiError("ALREADY_USED",
                       "Another account already uses this email or officer ID.", 409) from exc
