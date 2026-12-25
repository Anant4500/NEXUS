"""Test identities: one fixed user per role, and ways to act as them.

``headers_for`` starts a real session directly in the database, so ordinary
tests do not pay for password hashing. Signing in through the API itself is
covered by ``test_auth.py``.
"""

from __future__ import annotations

# There are two investigators so tests can verify isolation between
# same-role users.
ROLE_IDENTITIES = {
    "ANALYST":        {"email": "test-analyst@nexus.local", "role": "ANALYST"},
    "INVESTIGATOR":   {"email": "test-investigator@nexus.local", "role": "INVESTIGATOR"},
    "INVESTIGATOR_B": {"email": "test-investigator-b@nexus.local", "role": "INVESTIGATOR"},
    "SUPERVISOR":     {"email": "test-supervisor@nexus.local", "role": "SUPERVISOR"},
    "ADMIN":          {"email": "test-admin@nexus.local", "role": "ADMIN"},
}


def bearer(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def session_token(email: str, hours: float = 12) -> str:
    """A live session for an existing user. Negative hours: already expired."""
    from sqlalchemy import select

    from app.core.database import SessionLocal
    from app.models import User
    from app.security.sessions import create_session

    with SessionLocal() as db:
        user = db.scalars(select(User).where(User.email == email)).one()
        token = create_session(db, user, hours=hours)
        db.commit()
        return token


def headers_for(label: str) -> dict:
    return bearer(session_token(ROLE_IDENTITIES[label]["email"]))
