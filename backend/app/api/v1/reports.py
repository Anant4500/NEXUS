"""PDF reports of a case.

    GET  /cases/{id}/reports                        the reports made so far
    POST /cases/{id}/reports                        make one (not for analysts)
    GET  /cases/{id}/reports/{report_id}/download   the PDF
"""

from __future__ import annotations

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from ...schemas.v1 import CaseReportOut
from ...security.rbac import CurrentUser, get_current_user, require_roles
from ...services import case_report
from ...services.case_access import require_case_access
from .deps import get_db_checked

router = APIRouter(prefix="/cases/{case_id}/reports", tags=["case-reports"])


@router.get("", response_model=list[CaseReportOut], summary="The reports made so far, newest first")
def list_reports(case_id: int, db: Session = Depends(get_db_checked),
                 current: CurrentUser = Depends(get_current_user)):
    return case_report.list_reports(db, require_case_access(db, case_id, current))


@router.post("", response_model=CaseReportOut, status_code=201, summary="Make a PDF report of the case as it is now")
def create_report(case_id: int, db: Session = Depends(get_db_checked),
                  current: CurrentUser = Depends(require_roles("INVESTIGATOR", "SUPERVISOR"))):
    return case_report.create(db, require_case_access(db, case_id, current), current)


@router.get("/{report_id}/download", summary="The PDF, exactly as it was made")
def download_report(case_id: int, report_id: int, db: Session = Depends(get_db_checked),
                    current: CurrentUser = Depends(get_current_user)):
    case = require_case_access(db, case_id, current)
    report, stream = case_report.open_report(db, case, report_id, current)
    name = "".join(c if c.isalnum() or c in "-_" else "_" for c in case.case_number)
    return StreamingResponse(stream, media_type="application/pdf", headers={
        "Content-Disposition": f'attachment; filename="{name}_report_{report.number}.pdf"',
        "Content-Length": str(report.file_size), "X-Content-Type-Options": "nosniff", "Cache-Control": "no-store"})
