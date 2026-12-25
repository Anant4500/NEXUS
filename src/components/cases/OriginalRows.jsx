import { useState } from 'react';
import { Rows3 } from 'lucide-react';
import { Button } from '@/components/ui/Button';
import { documentService } from '@/services/v1';

const PAGE = 100;

/** "Show rows": the original rows of the file behind a grouped link. */
export function OriginalRows({ documentId, linkId, count }) {
  const [open, setOpen] = useState(false);
  const [data, setData] = useState(null);
  const [offset, setOffset] = useState(0);
  const [error, setError] = useState(null);

  const load = async (from) => {
    setError(null);
    try {
      setData(await documentService.getOriginalRows(documentId, linkId, from, PAGE));
      setOffset(from);
    } catch (err) {
      setError(err.message);
    }
  };

  const toggle = () => {
    if (!open && !data) load(0);
    setOpen(!open);
  };

  return (
    <div className="mt-1.5">
      <button
        type="button"
        onClick={toggle}
        aria-expanded={open}
        className="inline-flex items-center gap-1 text-[11.5px] font-medium text-navy-500 hover:text-navy-900"
      >
        <Rows3 className="h-3 w-3" aria-hidden />
        {open ? 'Hide rows' : `Show ${count === 1 ? 'the row' : `the ${count.toLocaleString('en-IN')} rows`} in the file`}
      </button>
      {open && error && <p className="mt-1 text-[11.5px] text-rose-600">{error}</p>}
      {open && data && (
        <div className="mt-2 max-h-[300px] max-w-full overflow-auto rounded-md border border-line">
          {data.sheets.map((sheet, i) => (
            <table key={i} className="w-full text-left text-[11.5px]">
              <thead className="sticky top-0 bg-slate-50">
                <tr>
                  <th className="px-2 py-1.5 font-medium text-navy-400">{sheet.sheet ? `${sheet.sheet}, row` : 'Row'}</th>
                  {sheet.columns.map((c) => <th key={c} className="whitespace-nowrap px-2 py-1.5 font-medium text-navy-600">{c}</th>)}
                </tr>
              </thead>
              <tbody className="divide-y divide-line-soft">
                {sheet.rows.map((r) => (
                  <tr key={r.row}>
                    <td className="figure px-2 py-1 text-navy-300">{r.row}</td>
                    {sheet.columns.map((c, col) => (
                      <td key={c} className="whitespace-nowrap px-2 py-1 text-navy-600">{r.cells[col] || ''}</td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          ))}
        </div>
      )}
      {open && data && data.total > PAGE && (
        <div className="mt-1.5 flex items-center gap-2 text-[11.5px] text-navy-400">
          <Button size="sm" variant="ghost" disabled={offset === 0} onClick={() => load(offset - PAGE)}>Earlier</Button>
          {offset + 1}–{Math.min(offset + PAGE, data.total)} of {data.total.toLocaleString('en-IN')}
          <Button size="sm" variant="ghost" disabled={offset + PAGE >= data.total} onClick={() => load(offset + PAGE)}>Later</Button>
        </div>
      )}
    </div>
  );
}
