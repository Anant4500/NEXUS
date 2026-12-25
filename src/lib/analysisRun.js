import { many } from '@/lib/utils';

/**
 * What to tell the user after "Run analysis".
 * @returns {{ kind: 'success' | 'info' | 'warning', text: string }}
 */
export function describeRun(run) {
  if (run.status === 'insufficient') {
    return { kind: 'warning', text: 'There is nothing to analyse yet. Accept some items and the links between them first.' };
  }
  const network = run.network_findings || 0;
  const found = many(run.findings_count || 0, 'finding') + (network ? `, and ${network} about the network` : '');
  return run.status === 'no_changes'
    ? { kind: 'info', text: `Nothing has changed since the last analysis (${found}).` }
    : { kind: 'success', text: `Analysis complete: ${found}.` };
}
