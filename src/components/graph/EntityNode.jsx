import { memo } from 'react';
import { Handle, Position } from 'reactflow';
import { ENTITY_TYPES } from '@/lib/constants';
import { cn, many, truncate } from '@/lib/utils';

/**
 * Custom React Flow node.
 * - Distinct accent per entity type (NEXUS palette), dashed style for
 *   evidence records.
 * - `dimmed` / `highlighted` support highlight modes and search.
 */
const EntityNode = memo(({ data }) => {
  const { entity, dimmed, highlighted } = data;
  const isEvidence = entity.type === 'evidence';
  const typeMeta = isEvidence
    ? { label: 'Evidence', color: 'var(--data-neutral)' }
    : ENTITY_TYPES[entity.type] || ENTITY_TYPES.asset;
  const color = typeMeta.color;

  return (
    <div
      className={cn(
        'nf-node flex h-[58px] w-[190px] items-center rounded-xl border bg-white px-2.5 transition-opacity',
        isEvidence ? 'border-dashed' : 'border-slate-200',
        highlighted ? 'border-teal-500 shadow-md ring-2 ring-teal-500/50' : 'shadow-card hover:shadow-md',
        dimmed ? 'opacity-20' : 'opacity-100'
      )}
      style={{ borderTop: `3px solid ${color}` }}
    >
      <Handle type="target" position={Position.Top} className="!invisible" />
      <div className="flex min-w-0 flex-1 items-center gap-2">
        <span
          style={{ backgroundColor: `color-mix(in srgb, ${color} 14%, transparent)`, color }}
          className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg text-[11px] font-bold"
        >
          {isEvidence ? 'EV' : typeMeta.label.slice(0, 2).toUpperCase()}
        </span>
        <div className="min-w-0 flex-1">
          <p className="truncate text-[12.5px] font-semibold leading-tight text-navy-800" title={entity.name}>
            {truncate(entity.name, 26)}
          </p>
          <p className="mt-0.5 flex items-center gap-1 whitespace-nowrap text-[10px] font-medium uppercase tracking-wide text-navy-300">
            {typeMeta.label}
            {!isEvidence && entity.connections > 0 && (
              <span className="rounded bg-slate-100 px-1 font-semibold normal-case text-navy-400">
                {many(entity.connections, 'link')}
              </span>
            )}
          </p>
        </div>
      </div>
      <Handle type="source" position={Position.Bottom} className="!invisible" />
    </div>
  );
});

EntityNode.displayName = 'EntityNode';
export default EntityNode;
