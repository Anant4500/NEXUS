import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { AlertTriangle, CheckCircle2, FileText, Link2, User } from 'lucide-react';
import { Badge } from '@/components/ui/Badge';
import { PageLoader } from '@/components/ui/LoadingState';
import { ErrorState } from '@/components/ui/ErrorState';
import { investigationService } from '@/services/v1';
import { formatEvidenceTime, words } from '@/lib/utils';

/** "50100... —TRANSFERRED_TO— 50100... (from x.csv): 1 transfer; row 2" -> "row 2" */
function whereInFile(description) {
  return description?.match(/(?:rows?|lines?|page|sheet) [\d][^;]*$/i)?.[0] || '';
}

/** "Ravi Kumar was at Pune · 03 Jul 2026 · 10:30 am" */
function statement(claim) {
  const what = [
    claim.subject_entity?.canonical_name || '?', words(claim.predicate),
    claim.object_entity?.canonical_name || claim.object_value || claim.location,
  ].filter(Boolean).join(' ');
  return claim.event_time ? `${what} · ${formatEvidenceTime(claim.event_time)}` : what;
}

const ROWS = {
  entities: (e) => ({ label: e.canonical_name, detail: words(e.entity_type) }),
  relationships: (r) => ({
    label: `${r.source?.canonical_name || '?'} ${words(r.relationship_type)} ${r.target?.canonical_name || '?'}`,
    detail: r.provenance?.snippet,
  }),
  evidence: (v) => ({
    label: v.document || words(v.evidence_type),
    to: v.document_id,
    detail: whereInFile(v.description),
    statements: v.claims,
  }),
};

export function ChainList({ icon: Icon, kind, rows, emptyNote, caseId }) {
  if (!rows || rows.length === 0) {
    return <p className="px-3 py-2 text-[11.5px] italic text-navy-400">{emptyNote}</p>;
  }
  return (
    <ul className="divide-y divide-line-soft">
      {rows.map((row) => {
        const { label, detail, to, statements } = ROWS[kind](row);
        return (
          <li key={row.id} className="flex gap-2 px-3 py-1.5">
            <Icon className="mt-0.5 h-3.5 w-3.5 shrink-0 text-navy-300" aria-hidden />
            <span className="min-w-0 break-words text-[12px] text-navy-700">
              {to ? (
                <Link to={`/cases/${caseId}/documents/${to}`} className="font-medium hover:underline">{label}</Link>
              ) : (
                <span className="font-medium">{label}</span>
              )}
              {detail && <span className="block text-[11px] text-navy-400">{detail}</span>}
              {statements?.map((c) => (
                <span key={c.id} className="block text-[11px] text-navy-500">{statement(c)}</span>
              ))}
            </span>
          </li>
        );
      })}
    </ul>
  );
}

/**
 * A finding resolved to its full evidence chain (phase 2, work item B+G).
 *
 * Expanding a finding fetches the backend's evidence-chain endpoint and
 * renders every confirmed row behind it — entities, relationships and
 * evidence, each with its source reference. When a link has no rows the
 * chain says so explicitly (``complete: false`` + ``missing`` notes)
 * instead of showing an empty box.
 */
export function FindingEvidenceChain({ caseId, findingId, open }) {
  const [data, setData] = useState(null);
  const [error, setError] = useState(null);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    if (!open) return;
    if (data) return;
    let live = true;
    setLoading(true);
    investigationService.getFindingDetail(caseId, findingId)
      .then((d) => { if (live) setData(d); })
      .catch((e) => { if (live) setError(e); })
      .finally(() => { if (live) setLoading(false); });
    return () => { live = false; };
  }, [open, caseId, findingId, data]);

  if (!open) return null;
  if (loading) return <div className="px-3 py-2"><PageLoader label="Loading evidence chain…" /></div>;
  if (error && !data) {
    return <div className="px-3 py-2"><ErrorState title="Evidence chain unavailable" description={error.message} /></div>;
  }
  if (!data) return null;

  const chain = data.evidence_chain || {};
  const complete = !!chain.complete;
  return (
    <div className="mt-2 rounded-md border border-line bg-surface-sunken/40">
      <div className="flex flex-wrap items-center gap-2 border-b border-line-soft px-3 py-2">
        {complete
          ? <CheckCircle2 className="h-3.5 w-3.5 text-emerald-600" aria-hidden />
          : <AlertTriangle className="h-3.5 w-3.5 text-amber-600" aria-hidden />}
        <span className="text-[11.5px] font-medium text-navy-600">The evidence behind it</span>
        <Badge variant={complete ? 'success' : 'warning'}>
          {complete ? 'complete' : 'incomplete'}
        </Badge>
      </div>
      <div className="grid gap-3 px-3 py-2 md:grid-cols-3">
        <div>
          <p className="mb-1 text-[10.5px] font-semibold uppercase tracking-wide text-navy-400">
            Who and what ({chain.entities?.length || 0})
          </p>
          <ChainList
            icon={User}
            kind="entities"
            rows={chain.entities}
            emptyNote="No accepted item is linked to this finding."
          />
        </div>
        <div>
          <p className="mb-1 text-[10.5px] font-semibold uppercase tracking-wide text-navy-400">
            Links ({chain.relationships?.length || 0})
          </p>
          <ChainList
            icon={Link2}
            kind="relationships"
            rows={chain.relationships}
            emptyNote="No accepted link belongs to this finding."
          />
        </div>
        <div>
          <p className="mb-1 text-[10.5px] font-semibold uppercase tracking-wide text-navy-400">
            Where it says so ({chain.evidence?.length || 0})
          </p>
          <ChainList
            icon={FileText}
            kind="evidence"
            caseId={caseId}
            rows={chain.evidence}
            emptyNote="No single record stands for this finding."
          />
        </div>
      </div>
      {chain.missing?.length > 0 && (
        <ul className="border-t border-line-soft px-3 py-2">
          {chain.missing.map((m, i) => (
            <li key={i} className="flex items-start gap-1.5 text-[11.5px] text-amber-700">
              <AlertTriangle className="mt-0.5 h-3 w-3 shrink-0" aria-hidden />
              {m}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

export default FindingEvidenceChain;
