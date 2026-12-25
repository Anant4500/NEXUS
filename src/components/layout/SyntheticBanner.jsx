/**
 * Stands above every page of a demonstration case, and cannot be dismissed:
 * nobody should take its made-up people and numbers for real ones, or a real
 * case for a made-up one. Real cases never show it.
 */
export function SyntheticBanner() {
  return (
    <div
      role="note"
      className="rounded-md border border-dashed px-4 py-1.5 text-center"
      style={{ background: 'var(--surface-sunken)', borderColor: 'var(--line-strong)' }}
    >
      <p className="font-mono text-[10px] uppercase tracking-[0.14em] text-navy-500">
        Demonstration case — every person, number and transaction in it is made up.
      </p>
    </div>
  );
}
