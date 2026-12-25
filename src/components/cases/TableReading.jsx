import { useState } from 'react';
import { AlertTriangle, Columns3 } from 'lucide-react';
import { Card, CardHeader } from '@/components/ui/Card';
import { Badge } from '@/components/ui/Badge';
import { Button } from '@/components/ui/Button';
import { useCanEdit } from '@/components/cases/EditOnly';
import { useCnaResource } from '@/hooks/useCnaResource';
import { useToast } from '@/context/ToastContext';
import { documentService } from '@/services/v1';

/** What a CSV or Excel file was read as. */
export const READ_AS = {
  calls: 'Call list',
  transfers: 'Bank transactions',
  statement: 'Bank statement',
  towers: 'Tower records',
  list: 'List',
  unclear: 'Columns not recognised',
};

/**
 * How NEXUS understood a CSV or Excel file: what each column means, the first
 * rows, and which rows could not be used. The meaning of a column can be
 * corrected as long as nothing from the file has been accepted or rejected.
 */
export function TableReading({ documentId, onChanged }) {
  const toast = useToast();
  const canEdit = useCanEdit();
  const { data, reload } = useCnaResource(() => documentService.getTable(documentId), [documentId]);
  const [edited, setEdited] = useState(null); // { [sheet]: roles } while choosing
  const [saving, setSaving] = useState(false);

  if (!data) return null;
  const canChoose = canEdit && !data.locked;
  const unclear = data.sheets.some((s) => s.needs_choice);
  const choosing = canChoose && (edited || unclear);
  const rolesOf = (i) => edited?.[i] ?? data.sheets[i].roles;
  const labels = Object.fromEntries(data.roles.map((r) => [r.value, r.label]));

  const choose = (sheet, column, role) =>
    setEdited((e) => ({
      ...e,
      [sheet]: rolesOf(sheet).map((r, i) => (i === column ? role || null : r)),
    }));

  const save = async () => {
    setSaving(true);
    try {
      await documentService.setColumns(documentId, Object.fromEntries(data.sheets.map((_, i) => [i, rolesOf(i)])));
      toast.info('Reading the file again…');
      setEdited(null);
      reload();
      onChanged();
    } catch (err) {
      toast.error(err.message);
    } finally {
      setSaving(false);
    }
  };

  return (
    <Card>
      <CardHeader
        title="How this file was read"
        subtitle={
          unclear && canChoose
            ? 'NEXUS could not tell what these columns mean. Choose a meaning for each column you need, then read the file again.'
            : 'The first rows of the file, and what NEXUS took each column for.'
        }
        actions={
          choosing ? (
            <>
              {edited && !unclear && (
                <Button size="sm" variant="ghost" onClick={() => setEdited(null)}>Cancel</Button>
              )}
              <Button size="sm" loading={saving} disabled={!edited} onClick={save}>Read the file again</Button>
            </>
          ) : canChoose ? (
            <Button size="sm" variant="outline" icon={Columns3} onClick={() => setEdited({})}>Change columns</Button>
          ) : null
        }
      />
      {data.sheets.map((sheet, i) => (
        <div key={i} className="border-b border-line-soft last:border-0">
          <div className="flex flex-wrap items-center gap-2 px-5 pt-3">
            {sheet.sheet && <span className="text-[12.5px] font-medium text-navy-800">{sheet.sheet}</span>}
            <Badge variant={sheet.needs_choice ? 'warning' : 'teal'}>
              {READ_AS[sheet.needs_choice ? 'unclear' : sheet.kind] || 'Nothing to read'}
            </Badge>
            <span className="figure text-[11px] text-navy-400">{sheet.rows.toLocaleString('en-IN')} rows</span>
          </div>
          {sheet.notes.map((note) => (
            <p key={note} className="flex items-start gap-2 px-5 pt-2 text-[12px] leading-relaxed text-amber-700">
              <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0" aria-hidden />
              {note}
            </p>
          ))}
          <div className="max-h-[340px] overflow-auto p-5 pt-3">
            <table className="text-left text-[12px]">
              <thead className="sticky top-0 bg-surface">
                <tr className="align-bottom">
                  <th className="px-2 pb-2 text-[10.5px] font-medium text-navy-300">Row</th>
                  {sheet.columns.map((name, col) => {
                    const role = rolesOf(i)[col];
                    return (
                      <th key={name} className="min-w-[120px] px-2 pb-2 font-medium">
                        <span className="block text-navy-800">{name}</span>
                        {choosing ? (
                          <select
                            aria-label={`Meaning of ${name}`}
                            value={role || ''}
                            onChange={(e) => choose(i, col, e.target.value)}
                            className="mt-1 w-full rounded-md border border-line bg-surface px-1.5 py-1 text-[11.5px] font-normal text-navy-700"
                          >
                            <option value="">Not used</option>
                            {data.roles.filter((r) => r.value !== 'ignore' || role === 'ignore').map((r) => (
                              <option key={r.value} value={r.value}>{r.label}</option>
                            ))}
                          </select>
                        ) : (
                          <span className={`block text-[11px] font-normal ${role && role !== 'ignore' ? 'text-teal-700' : 'text-navy-300'}`}>
                            {role && role !== 'ignore' ? labels[role] : 'Not used'}
                          </span>
                        )}
                      </th>
                    );
                  })}
                </tr>
              </thead>
              <tbody className="divide-y divide-line-soft">
                {sheet.preview.map((r) => (
                  <tr key={r.row}>
                    <td className="figure px-2 py-1.5 text-[10.5px] text-navy-300">{r.row}</td>
                    {sheet.columns.map((name, col) => (
                      <td key={name} className="whitespace-nowrap px-2 py-1.5 text-navy-600">{r.cells[col] || ''}</td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      ))}
      {canEdit && data.locked && (
        <p className="border-t border-line-soft px-5 py-2.5 text-[11.5px] text-navy-400">{data.locked}</p>
      )}
    </Card>
  );
}
