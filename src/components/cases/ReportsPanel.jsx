import { useCallback, useState } from 'react';
import { Download, FileText, ScrollText } from 'lucide-react';
import { Card, CardHeader } from '@/components/ui/Card';
import { Badge } from '@/components/ui/Badge';
import { Button, buttonClasses } from '@/components/ui/Button';
import { EmptyState } from '@/components/ui/EmptyState';
import { ErrorState } from '@/components/ui/ErrorState';
import { EditOnly } from '@/components/cases/EditOnly';
import { useToast } from '@/context/ToastContext';
import { useCnaResource } from '@/hooks/useCnaResource';
import { analysisService, reportService } from '@/services/v1';
import { formatDateTime, formatFileSize } from '@/lib/utils';

/** The list of finished reports. `current`: state of the case data right now. */
export function ReportsBody({ caseId, reports, current }) {
  if (!reports.length) {
    return (
      <EmptyState
        compact
        icon={ScrollText}
        title="No report yet"
        description="A report has the files, people, phones, a picture of the connections, calls, money, patterns, contradictions and a timeline, each with its source."
      />
    );
  }
  return (
    <ul className="divide-y divide-line-soft">
      {reports.map((r) => (
        <li key={r.id} className="flex flex-wrap items-center gap-x-4 gap-y-2 px-5 py-3">
          <div className="min-w-0 flex-1">
            <p className="flex flex-wrap items-center gap-2 text-[13px] font-medium text-navy-900">
              Report {r.number}
              {current && r.graph_version !== current && <Badge variant="warning">The case has changed since</Badge>}
            </p>
            <p className="mt-0.5 text-[12px] text-navy-500">
              Made by {r.created_by_name || 'a former user'}, {formatDateTime(r.created_at)} · {r.pages} pages ·{' '}
              {formatFileSize(r.file_size)}
            </p>
            <p className="figure mt-1 break-all text-[10px] text-navy-400" title="A copy with another fingerprint has been changed.">
              Fingerprint (SHA-256): {r.sha256}
            </p>
          </div>
          <a href={reportService.downloadUrl(caseId, r.id)} download className={buttonClasses('outline', 'sm')}>
            <Download className="h-3.5 w-3.5 shrink-0" aria-hidden />
            Download PDF
          </a>
        </li>
      ))}
    </ul>
  );
}

/**
 * Make and download PDF reports.
 *
 * `status` is the analysis status of the case. A report without up-to-date
 * results would miss the most useful chapters, so the analysis runs first when
 * something has changed. A closed case cannot be analysed any more.
 */
export function ReportsPanel({ caseId, status, onChanged }) {
  const toast = useToast();
  const [step, setStep] = useState(null);
  const { data, error, reload } = useCnaResource(
    useCallback(() => reportService.listReports(caseId), [caseId]),
    [caseId]
  );
  const analyseFirst = ['stale', 'not-analyzed'].includes(status?.state) && status.workflow_state !== 'CLOSED';

  const create = async () => {
    try {
      if (analyseFirst) {
        setStep('Running the analysis…');
        await analysisService.runCaseAnalysis(caseId);
      }
      setStep('Making the PDF…');
      const report = await reportService.createReport(caseId);
      toast.success(`Report ${report.number} is ready (${report.pages} pages).`);
      reload();
      onChanged?.();
    } catch (err) {
      toast.error(err.message || 'The report could not be made.');
    } finally {
      setStep(null);
    }
  };

  return (
    <Card>
      <CardHeader
        title="PDF reports"
        subtitle={
          analyseFirst
            ? 'The analysis is not up to date. It runs first, so that the report has the latest results.'
            : 'Each report shows the case as it was at that moment and is kept unchanged. For newer data, make a new one.'
        }
        actions={
          <EditOnly>
            <Button icon={FileText} loading={Boolean(step)} disabled={!status} onClick={create}>
              {step || 'Make a report'}
            </Button>
          </EditOnly>
        }
      />
      {error && !data ? (
        <ErrorState title="The reports could not be loaded" description={error.message} onRetry={reload} />
      ) : (
        data && <ReportsBody caseId={caseId} reports={data} current={status?.graph_version} />
      )}
    </Card>
  );
}
