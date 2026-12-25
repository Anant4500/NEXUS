"""Audit helper for the platform: one row per action, with the signed-in
user who did it. Accounts and sign-in live in ``account_service``.
"""

from __future__ import annotations

import logging

from ..models import AuditLog
from ..security.rbac import CurrentUser

logger = logging.getLogger("nexus.auth")


def record_audit(db, current: CurrentUser | None, action: str,
                 resource_type: str | None = None,
                 resource_id: str | None = None,
                 metadata: dict | None = None) -> None:
    """Append a row to the platform audit table (best effort).

    The actor is the signed-in user — never a value supplied by the client.
    """
    try:
        db.add(AuditLog(
            user_id=current.user.id if current else None,
            action=action, resource_type=resource_type, resource_id=resource_id,
            meta=metadata,   # attribute is `meta` (column name "metadata")
        ))
        db.commit()
    except Exception as exc:  # noqa: BLE001 — audit must not break the request
        db.rollback()
        logger.warning("Audit write failed for %s: %s", action, exc)
