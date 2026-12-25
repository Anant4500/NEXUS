import { useCallback, useState } from 'react';
import { Play } from 'lucide-react';
import { Card, CardHeader } from '@/components/ui/Card';
import { Badge } from '@/components/ui/Badge';
import { Button } from '@/components/ui/Button';
import { EditOnly } from '@/components/cases/EditOnly';
import { FreshnessBadge } from '@/components/cases/FreshnessBadge';
import {
  InvestigationContradictionsPanel,
  InvestigationGapsPanel,
  InvestigationHypothesesPanel,
  makeGraphHighlighter,
} from '@/components/cases/InvestigationPanels';
import { useToast } from '@/context/ToastContext';
import { useCnaResource } from '@/hooks/useCnaResource';
import { analysisService, caseService, investigationService } from '@/services/v1';
import { describeRun } from '@/lib/analysisRun';
import { useCaseFile } from './CaseLayout';

const TONE = { HIGH: 'danger', MEDIUM: 'warning', LOW: 'neutral' };

/** What was written down for the demonstration cases, below the results of the analysis. */
export function NotedRecords({ records }) {
  if (!records?.length) return null;
  return (
    <Card>
      <CardHeader title="Also noted in this case" subtitle="Written down for this demonstration case, not found by the analysis" />
      <ul className="divide-y divide-line-soft">
        {records.map((r) => (
          <li key={r.id} className="px-4 py-3">
            <p className="flex flex-wrap items-center gap-2 text-[13px] font-medium text-navy-800">
              {r.title}
              {TONE[r.severity || r.priority] && (
                <Badge variant={TONE[r.severity || r.priority]}>{(r.severity || r.priority).toLowerCase()}</Badge>
              )}
            </p>
            {r.description && <p className="mt-1 max-w-3xl text-[12px] leading-relaxed text-navy-500">{r.description}</p>}
          </li>
        ))}
      </ul>
    </Card>
  );
}

/**
 * One kind of result on a tab of its own: what the analysis found, how current
 * it is, and a button to run the analysis when it is not.
 */
function ResultPage({ panel: Panel, noted }) {
  const { caseFile: c } = useCaseFile();
  const toast = useToast();
  const onHighlight = makeGraphHighlighter(c.id);
  const [reloadKey, setReloadKey] = useState(0);
  const [running, setRunning] = useState(false);
  const { data: status } = useCnaResource(
    useCallback(() => investigationService.getInvestigationStatus(c.id), [c.id, reloadKey]),
    [c.id, reloadKey]
  );
  const { data: records } = useCnaResource(() => noted(c.id), [c.id]);
  const outdated = ['stale', 'not-analyzed'].includes(status?.state);

  const run = async () => {
    setRunning(true);
    try {
      const { kind, text } = describeRun(await analysisService.runCaseAnalysis(c.id));
      toast[kind](text);
      setReloadKey((k) => k + 1);
    } catch (err) {
      toast.error(err.message || 'The analysis could not be run.');
    } finally {
      setRunning(false);
    }
  };

  return (
    <div className="space-y-4">
      <div className="flex min-h-8 flex-wrap items-center justify-between gap-2">
        <FreshnessBadge analysis={status} />
        {outdated && (
          <EditOnly>
            <Button icon={Play} loading={running} onClick={run}>Run analysis</Button>
          </EditOnly>
        )}
      </div>
      <Panel
        caseId={c.id}
        reloadKey={reloadKey}
        analyzed={!!status?.analyzed}
        insufficient={!!status?.insufficient}
        onHighlight={onHighlight}
      />
      <NotedRecords records={records} />
    </div>
  );
}

export function CaseHypothesesPage() {
  return <ResultPage panel={InvestigationHypothesesPanel} noted={caseService.listHypotheses} />;
}

export function CaseContradictionsPage() {
  return <ResultPage panel={InvestigationContradictionsPanel} noted={caseService.listContradictions} />;
}

export function CaseGapsPage() {
  return <ResultPage panel={InvestigationGapsPanel} noted={caseService.listGaps} />;
}
