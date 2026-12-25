"""What the bell in the top bar shows.

A person hears about what *others* did in the cases they are on the team of,
and about what became of the files. Nothing is stored for it: the audit log
already says who did what in which case, so an alert is a line of that log in
plain words. That also keeps it to need-to-know. Somebody who leaves a case
no longer sees its alerts, and nobody hears of a case they are not on.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sqlalchemy import and_, or_, select
from sqlalchemy.orm import Session

from ..models import AuditLog, Case, CaseMember, Document, User
from ..security.rbac import CurrentUser

DAYS, MOST, SAME_TIME = 30, 30, timedelta(minutes=30)

KINDS = ("files", "analysis", "reports", "team", "accounts")
ACTIONS = {
    "DOCUMENT_PROCESSING_COMPLETED": "files", "DOCUMENT_PROCESSING_FAILED": "files",
    "ANALYSIS_RUN": "analysis", "RECALCULATE": "analysis", "REPORT_CREATED": "reports",
    "TEAM_MEMBER_ADDED": "team", "TEAM_ROLE_CHANGED": "team", "TEAM_MEMBER_REMOVED": "team", "CASE_CLOSED": "team",
    "ACCOUNT_REQUESTED": "accounts",
}


def _many(n: int, one: str, more: str = "") -> str:
    return f"{n:,} {one if n == 1 else more or one + 's'}"


def _rows(db: Session, user: User) -> list[AuditLog]:
    """The lines of the audit log this person may hear about, newest first."""
    joined = dict(db.execute(select(CaseMember.case_id, CaseMember.added_at)
                             .where(CaseMember.user_id == user.id)).all())
    case_id = AuditLog.meta["case_id"].as_integer()
    about_me = AuditLog.meta["user_id"].as_integer() == user.id
    mine = [case_id.in_(joined), and_(AuditLog.action == "TEAM_MEMBER_REMOVED", about_me)]
    if user.role == "ADMIN":
        mine.append(AuditLog.action == "ACCOUNT_REQUESTED")
    rows = db.scalars(select(AuditLog).where(
        AuditLog.action.in_(ACTIONS), AuditLog.timestamp >= datetime.now(timezone.utc) - timedelta(days=DAYS),
        or_(*mine)).order_by(AuditLog.id.desc()).limit(300))

    def wanted(row: AuditLog) -> bool:
        meta = row.meta or {}
        if row.action.startswith("TEAM_"):  # who else joins is on the Team tab
            return meta.get("user_id") == user.id and row.user_id != user.id
        if row.action == "ACCOUNT_REQUESTED":
            return True
        if row.timestamp < joined[meta["case_id"]]:
            return False
        return ACTIONS[row.action] == "files" or row.user_id != user.id
    return [r for r in rows if wanted(r)]


def feed(db: Session, user: User) -> list[dict]:
    rows = _rows(db, user)
    off = set(user.alerts_off or [])
    names = dict(db.execute(select(User.id, User.name).where(User.id.in_({r.user_id for r in rows if r.user_id}))).all())
    cases = {c.id: c for c in db.scalars(select(Case).where(Case.id.in_(
        {(r.meta or {}).get("case_id") for r in rows} - {None})))}
    files = {str(d.id): d for d in db.scalars(select(Document).where(Document.id.in_(
        {int(r.resource_id) for r in rows if ACTIONS[r.action] == "files"})))}
    asking = {str(u.id): u for u in db.scalars(select(User).where(User.id.in_(
        {int(r.resource_id) for r in rows if r.action == "ACCOUNT_REQUESTED"})))}

    out: list[dict] = []
    # per person and case, the alert that further files of the same upload are
    # added to: two people may be uploading at the same time
    ready: dict[tuple, dict] = {}
    for row in rows:
        kind, meta = ACTIONS[row.action], row.meta or {}
        case = cases.get(meta.get("case_id"))
        if kind in off or (case is None and kind != "accounts"):
            continue
        who = names.get(row.user_id, "Somebody")
        page = f"/cases/{case.id}" if case else None
        title, detail = None, ""

        if kind == "files":
            file = files.get(row.resource_id)
            if file is None:
                continue  # deleted since
            by = "" if row.user_id in (None, user.id) else f"From {who}. "
            if row.action == "DOCUMENT_PROCESSING_FAILED":
                title, detail, page = f"{file.filename} could not be read", by + (file.processing_error or ""), f"{page}/documents"
            elif file.read_as == "unclear":
                title, detail = f"{file.filename}: say what its columns mean", by
                page = f"{page}/documents/{file.id}"
            else:
                found = meta.get("entities", 0)
                same = ready.get((row.user_id, case.id))
                if same and same["_at"] - row.timestamp < SAME_TIME:
                    same["_files"] += 1
                    same["_found"] += found
                    same["_at"] = row.timestamp
                    same["title"] = f"{same['_files']} files are ready to review"
                    same["detail"] = by + f"{_many(same['_found'], 'item')} found."
                    same["link"] = f"/cases/{case.id}/review"
                    continue
                title = f"{file.filename} is ready to review"
                detail = by + (f"{_many(found, 'item')} found." if found else "Nothing was found in it.")
                page = f"{page}/documents/{file.id}"
        elif kind == "analysis":
            if meta.get("status") != "completed":
                continue
            title, page = f"{who} ran the analysis", f"{page}/investigation"
            detail = " and ".join(_many(meta[key], one) for key, one in (
                ("patterns", "suspicious pattern"), ("contradictions", "contradiction")) if meta.get(key)) or (
                "No suspicious patterns and no contradictions")
            detail += "."
        elif kind == "reports":
            title, page = f"{who} made report {meta.get('number', '')}".strip(), f"{page}/reports"
        elif row.action == "CASE_CLOSED":
            title = f"{who} closed the case"
        elif row.action == "TEAM_MEMBER_REMOVED":
            title, page = f"{who} took you off the team", None
        elif row.action == "TEAM_MEMBER_ADDED":
            title = f"{who} added you to the team" + (" as its lead" if meta.get("team_role") == "LEAD" else "")
        elif row.action == "TEAM_ROLE_CHANGED":
            title = f"{who} made you {'a lead' if meta.get('team_role') == 'LEAD' else 'a member'} of the team"
        else:
            person = asking.get(row.resource_id)
            if person is None or person.status != "PENDING":
                continue  # already decided
            title, detail, page = f"{person.name} asks for an account", person.email, "/users"

        item = {"id": row.id, "kind": kind, "title": title, "detail": detail, "link": page,
                "case_number": case.case_number if case else None, "case_title": case.title if case and page else None,
                "at": row.timestamp, "unread": row.id > (user.alerts_seen_id or 0)}
        if kind == "files" and title.endswith("is ready to review"):
            ready[row.user_id, case.id] = item
            item.update(_at=row.timestamp, _files=1, _found=meta.get("entities", 0))
        out.append(item)
    return [{k: v for k, v in item.items() if not k.startswith("_")} for item in out[:MOST]]


def seen(db: Session, current: CurrentUser, up_to: int) -> None:
    """Everything up to this alert has been looked at."""
    if up_to > (current.user.alerts_seen_id or 0):
        current.user.alerts_seen_id = up_to
        db.commit()


def choose(db: Session, current: CurrentUser, off: list[str]) -> None:
    current.user.alerts_off = [k for k in KINDS if k in off]
    db.commit()
