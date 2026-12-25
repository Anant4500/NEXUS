/** v1 case reports: PDFs that are made once, numbered and kept. */
import { request } from './client';

/** The reports made so far, newest first. */
export function listReports(caseId) {
  return request('get', `/cases/${caseId}/reports`);
}

/** Make a PDF report of the case as it is now. Large cases take a while. */
export function createReport(caseId) {
  return request('post', `/cases/${caseId}/reports`, {}, { timeout: 180000 });
}

/** Address of the PDF, for a download link. */
export function downloadUrl(caseId, reportId) {
  return `/api/v1/cases/${caseId}/reports/${reportId}/download`;
}
