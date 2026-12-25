import { memo } from 'react';
import { BaseEdge, EdgeLabelRenderer, useStore } from 'reactflow';
import { BOX } from './layout';

/** Where the line between two boxes crosses the border of the first. */
function border(from, to) {
  const c = { x: from.x + BOX.width / 2, y: from.y + BOX.height / 2 };
  const dx = to.x + BOX.width / 2 - c.x;
  const dy = to.y + BOX.height / 2 - c.y;
  if (!dx && !dy) return c;
  const reach = Math.min(
    dx ? (BOX.width / 2 + 3) / Math.abs(dx) : Infinity,
    dy ? (BOX.height / 2 + 3) / Math.abs(dy) : Infinity
  );
  return { x: c.x + dx * reach, y: c.y + dy * reach };
}

const isClose = (state) => state.transform[2] >= 0.6;

/**
 * A straight line from box to box with an arrow at the receiving end. The
 * words on it only show from close up; from afar they would cover the picture.
 */
export const LinkEdge = memo(function LinkEdge({ id, data, label, style, markerEnd }) {
  const close = useStore(isClose);
  const a = border(data.from, data.to);
  const b = border(data.to, data.from);
  return (
    <>
      <BaseEdge id={id} path={`M ${a.x},${a.y} L ${b.x},${b.y}`} style={style} markerEnd={markerEnd} />
      {close && style.opacity > 0.1 && (
        <EdgeLabelRenderer>
          <span
            className="pointer-events-none absolute rounded bg-slate-50 px-1 text-[10px] font-medium text-navy-500"
            style={{ transform: `translate(-50%, -50%) translate(${(a.x + b.x) / 2}px, ${(a.y + b.y) / 2}px)` }}
          >
            {label}
          </span>
        </EdgeLabelRenderer>
      )}
    </>
  );
});