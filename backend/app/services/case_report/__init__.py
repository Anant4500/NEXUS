"""PDF reports of a case.

A report is made once, numbered and kept, together with who made it, when, and
its SHA-256 fingerprint. Downloading it later gives the very same file, also
when the case has moved on; for newer data one makes a new report.
"""

from __future__ import annotations

import hashlib
import io
import logging
import time

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ...core.errors import ApiError, not_found
from ...core.pdf_lock import PYMUPDF
from ...core.storage import StorageError, get_storage
from ...models import Case, CaseReport
from ...models.models import utcnow
from ...security.rbac import CurrentUser
from ..auth_service import record_audit

logger = logging.getLogger(__name__)


def render(db: Session, case: Case, number: int, by: str, at) -> tuple[bytes, int, str]:
    """(the PDF, its number of pages, the state of the data it shows)"""
    try:
        import pymupdf  # noqa: F401
    except ImportError as exc:
        raise ApiError("REPORT_UNAVAILABLE", "Reports need the program part 'pymupdf', which is not installed "
                       "on this server.", 503) from exc
    from . import chapters
    from .facts import Facts, clock
    from .layout import Sheet, esc

    facts = Facts(db, case)
    made = {"number": number, "by": by, "at": at}
    plan = chapters.plan(facts, made)
    marking = "Made-up demonstration data" if case.is_synthetic else "Confidential. Only for this investigation"
    with PYMUPDF:
        sheet = Sheet(f"{esc(case.case_number)} · Investigation report {number}", marking,
                      f"Made by {esc(by)}, {clock(at)} · NEXUS")
        chapters.first_page(sheet, facts, made, [title for title, _ in plan])
        sheet.new_page()
        for title, draw in plan:
            sheet.heading(title)
            draw(sheet, facts)
        data, pages = sheet.finish(f"{case.case_number}: {case.title}", by)
    return data, pages, facts.version


def _next_number(db: Session, case: Case, current: CurrentUser) -> CaseReport:
    """Two people may make a report at the same moment; each gets a number."""
    case_id = case.id
    for _ in range(5):
        last = db.scalar(select(func.max(CaseReport.number)).where(CaseReport.case_id == case_id)) or 0
        report = CaseReport(case_id=case_id, number=last + 1, created_by=current.user.id, created_at=utcnow())
        db.add(report)
        try:
            db.commit()
            return report
        except IntegrityError:
            db.rollback()
    raise ApiError("REPORT_BUSY", "Somebody else is making reports of this case. Please try again.", 409)


def create(db: Session, case: Case, current: CurrentUser) -> CaseReport:
    started = time.monotonic()
    report = _next_number(db, case, current)
    key = f"cases/{case.id}/reports/{report.id}.pdf"
    try:
        data, pages, version = render(db, case, report.number, current.user.name, report.created_at)
        get_storage().save(key, data, content_type="application/pdf")
    except Exception as exc:
        db.rollback()
        db.delete(report)
        db.commit()
        if isinstance(exc, ApiError):
            raise
        logger.exception("Report of case %s failed", case.id)
        raise ApiError("REPORT_FAILED", "The report could not be made. The server log says why.", 500) from exc
    report.storage_path, report.sha256 = key, hashlib.sha256(data).hexdigest()
    report.file_size, report.pages, report.graph_version = len(data), pages, version
    record_audit(db, current, "REPORT_CREATED", "case_report", str(report.id),
                 {"case_id": case.id, "number": report.number, "pages": pages, "sha256": report.sha256})
    db.commit()
    db.refresh(report)
    logger.info("Report %s of case %s: %s pages in %.1f s", report.number, case.id, pages, time.monotonic() - started)
    return report


def list_reports(db: Session, case: Case) -> list[CaseReport]:
    """Newest first. A report without a fingerprint is still being made."""
    return list(db.scalars(select(CaseReport).where(CaseReport.case_id == case.id, CaseReport.sha256.is_not(None))
                           .order_by(CaseReport.number.desc())))


def open_report(db: Session, case: Case, report_id: int, current: CurrentUser) -> tuple[CaseReport, io.BytesIO]:
    report = db.get(CaseReport, report_id)
    if report is None or report.case_id != case.id or not report.sha256:
        not_found("REPORT_NOT_FOUND", "This report does not exist.")
    try:
        data = get_storage().open(report.storage_path).getvalue()
    except StorageError:
        not_found("REPORT_FILE_MISSING", "The file of this report is missing on the server.")
    if hashlib.sha256(data).hexdigest() != report.sha256:
        raise ApiError("REPORT_CHANGED", "The file of this report was changed after it was made, so it is not handed "
                       "out. Make a new report, and tell your administrator.", 409)
    record_audit(db, current, "REPORT_DOWNLOADED", "case_report", str(report.id),
                 {"case_id": case.id, "number": report.number})
    db.commit()
    return report, io.BytesIO(data)
