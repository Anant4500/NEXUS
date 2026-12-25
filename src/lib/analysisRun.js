/**
 * What to tell the user after "Run analysis".
 * @returns {{ kind: 'success' | 'info' | 'warning', text: string }}
 */
export function describeRun(run) {
  if (run.status === 'insufficient') {
    return { kind: 'warning', text: 'There is nothing to analyse yet. Accept some items and the links between them first.' };
  }
  const findings = (run.findings_count || 0) + (run.network_findings || 0);
  const found = findings === 1 ? '1 finding' : `${findings} findings`;
  return run.status === 'no_changes'
    ? { kind: 'info', text: `Nothing has changed since the last analysis (${found}).` }
    : { kind: 'success', text: `Analysis complete: ${found}.` };
}
