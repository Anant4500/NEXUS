"""Login sessions, and the limit on failed sign-ins.

A session is a long random token. The browser keeps it in a cookie that page
scripts cannot read; the database keeps only its SHA-256, so reading the
database does not let anyone sign in. Because sessions are rows, signing out,
changing a password or switching an account off takes effect at once, on
every server that shares the database.
"""

from __future__ import annotations

import hashlib
import secrets
import threading
import time
from collections import defaultdict, deque
from datetime import timedelta

from fastapi import Request, Response
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from ..core.config import get_settings
from ..core.errors import ApiError
from ..models import User, UserSession
from ..models.models import utcnow

COOKIE_NAME = "nexus_session"

# Failed sign-ins are remembered per email. This bounds the memory someone
# can use up by trying many made-up addresses.
MAX_TRACKED_EMAILS = 10_000


def _digest(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


# ------------------------------------------------------------------ sessions

def create_session(db: Session, user: User, hours: float | None = None) -> str:
    """Start a session and return its token. The caller commits."""
    db.execute(delete(UserSession).where(UserSession.expires_at < utcnow()))
    token = secrets.token_urlsafe(32)
    lifetime = get_settings().session_hours if hours is None else hours
    db.add(UserSession(user_id=user.id, token_hash=_digest(token),
                       expires_at=utcnow() + timedelta(hours=lifetime)))
    return token


def find_session(db: Session, token: str | None) -> UserSession | None:
    """The live session for a token, or None if unknown or expired."""
    if not token:
        return None
    session = db.scalar(select(UserSession).where(
        UserSession.token_hash == _digest(token)))
    if session is None or session.expires_at <= utcnow():
        return None
    return session


def end_sessions(db: Session, user_id: int, keep: int | None = None) -> None:
    """End every session of a user, optionally keeping one. Caller commits."""
    stmt = delete(UserSession).where(UserSession.user_id == user_id)
    if keep is not None:
        stmt = stmt.where(UserSession.id != keep)
    db.execute(stmt)


# ----------------------------------------------------------------- transport

def token_from_request(request: Request) -> str | None:
    """The browser sends the cookie; scripts may send a Bearer header.

    A header, when present, is the only thing considered: a bad one must fail
    rather than fall back to whoever is signed in to the browser.
    """
    header = request.headers.get("authorization")
    if header is not None:
        scheme, _, token = header.strip().partition(" ")
        return token.strip() or None if scheme.lower() == "bearer" else None
    return request.cookies.get(COOKIE_NAME)


def _cookie_options(request: Request) -> dict:
    return {
        "httponly": True,          # not readable by page scripts
        "samesite": "strict",      # never sent on requests from other sites
        "secure": (get_settings().app_env == "production"
                   or request.url.scheme == "https"),
        "path": "/",
    }


def set_cookie(request: Request, response: Response, token: str) -> None:
    response.set_cookie(COOKIE_NAME, token,
                        max_age=int(get_settings().session_hours * 3600),
                        **_cookie_options(request))


def clear_cookie(request: Request, response: Response) -> None:
    response.delete_cookie(COOKIE_NAME, **_cookie_options(request))


# ------------------------------------------------------------ failed sign-ins

class LoginLimiter:
    """Slows password guessing: a few failures per email, then a pause.

    Counted for every email that is tried, whether or not it has an account,
    so being paused reveals nothing. Kept in memory per server process.

    A try counts as failed from its start until ``succeeded`` takes it back.
    Checking a password takes a while, and whoever sends many guesses at the
    same moment would otherwise have them all checked before one is counted.
    """

    def __init__(self, attempts: int = 5, window_seconds: int = 15 * 60):
        self.attempts, self.window = attempts, window_seconds
        self._failures: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def _recent(self, email: str) -> deque[float]:
        times = self._failures[email]
        while times and times[0] <= time.monotonic() - self.window:
            times.popleft()
        return times

    def start(self, email: str) -> None:
        """Count one try, or refuse it."""
        with self._lock:
            if email not in self._failures and len(self._failures) >= MAX_TRACKED_EMAILS:
                self._failures.pop(next(iter(self._failures)))   # oldest
            times = self._recent(email)
            if len(times) < self.attempts:
                times.append(time.monotonic())
                return
            wait = int(times[0] + self.window - time.monotonic()) + 1
        raise ApiError(
            "TOO_MANY_ATTEMPTS",
            f"Too many failed attempts. Try again in {max(1, round(wait / 60))} minute(s).",
            429, headers={"Retry-After": str(wait)})

    def succeeded(self, email: str) -> None:
        with self._lock:
            self._failures.pop(email, None)


login_limiter = LoginLimiter()
