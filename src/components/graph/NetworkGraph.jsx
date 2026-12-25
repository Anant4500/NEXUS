import { useMemo } from 'react';
import ReactFlow, { Background, Controls, MarkerType } from 'reactflow';
import 'reactflow/dist/style.css';
import EntityNode from './EntityNode';
import { computeNetworkLayout } from './layout';
import { LinkEdge } from './LinkEdge';
import { RELATIONSHIP_TYPES } from '@/lib/constants';

const nodeTypes = { entity: EntityNode };
const edgeTypes = { link: LinkEdge };
const NONE = []; // one shared empty list: a new one on every render would redo the layout

function edgeLabel(rel) {
  if (rel.label) return rel.label;
  const meta = RELATIONSHIP_TYPES[rel.type] || RELATIONSHIP_TYPES.associate;
  return meta.label;
}

/**
 * React Flow network graph.
 *
 * - Layout is computed ONCE per full dataset (d3-force, static) — filtering,
 *   expansion and highlight changes never reshuffle positions.
 * - `visibleIds` controls which nodes render (controlled expansion keeps the
 *   graph small); `highlightIds` dims everything outside the highlight set.
 * - `onlyRenderVisibleElements` avoids rendering off-screen nodes.
 *
 * Callbacks: onSelect(entityId|null), onEdgeSelect(relationship).
 *
 * React Flow finds nodes by *text* id. With the numeric ids of the API it never
 * learns their size and keeps every node hidden, so ids are converted here.
 */
export function NetworkGraph({
  entities = NONE,
  relationships = NONE,
  evidenceNodes = NONE,
  evidenceEdges = NONE,
  visibleIds = null,
  highlightIds = null,
  selectedId,
  onSelect,
  onEdgeSelect,
  height = 'h-[480px]',
}) {
  const layout = useMemo(
    () => computeNetworkLayout([...entities, ...evidenceNodes], [...relationships, ...evidenceEdges]),
    [entities, relationships, evidenceNodes, evidenceEdges]
  );

  const nodes = useMemo(
    () =>
      layout.nodes
        .filter((n) => !visibleIds || visibleIds.has(n.id))
        .map((entity) => ({
          id: String(entity.id),
          type: 'entity',
          position: { x: entity.x, y: entity.y },
          data: {
            entity,
            dimmed: Boolean(highlightIds) && !highlightIds.has(entity.id),
            highlighted: Boolean(highlightIds?.has(entity.id)),
          },
        })),
    [layout, visibleIds, highlightIds]
  );

  const place = useMemo(() => new Map(layout.nodes.map((n) => [n.id, { x: n.x, y: n.y }])), [layout]);

  const edges = useMemo(
    () =>
      layout.links
        .filter((l) => !visibleIds || (visibleIds.has(l.sourceId) && visibleIds.has(l.targetId)))
        .map((l) => {
          const meta = RELATIONSHIP_TYPES[l.type] || RELATIONSHIP_TYPES.associate;
          const dim = Boolean(highlightIds) && !(highlightIds.has(l.sourceId) && highlightIds.has(l.targetId));
          return {
            id: String(l.id),
            source: String(l.sourceId),
            target: String(l.targetId),
            label: edgeLabel(l),
            type: 'link',
            data: { rel: l, from: place.get(l.sourceId), to: place.get(l.targetId) },
            // who called whom, who paid whom
            markerEnd: { type: MarkerType.ArrowClosed, color: meta.color, width: 16, height: 16 },
            style: {
              stroke: meta.color,
              strokeWidth: 1 + (l.strength || 50) / 45,
              opacity: dim ? 0.05 : 0.75,
            },
          };
        }),
    [layout, place, visibleIds, highlightIds]
  );

  return (
    <div className={`${height} w-full`}>
      <ReactFlow
        nodes={nodes}
        edges={edges}
        nodeTypes={nodeTypes}
        edgeTypes={edgeTypes}
        onNodeClick={(_, node) => onSelect?.(node.data.entity.id)}
        onEdgeClick={(_, edge) => onEdgeSelect?.(edge.data.rel)}
        onPaneClick={() => onSelect?.(null)}
        fitView
        fitViewOptions={{ padding: 0.08, maxZoom: 1 }}
        minZoom={0.15}
        maxZoom={1.8}
        nodesConnectable={false}
        nodesDraggable={false}
        panOnScroll
        onlyRenderVisibleElements
        deleteKeyCode={null}
        elevateEdgesOnSelect
      >
        <Background color="var(--ink-300)" gap={18} size={1} />
        <Controls showInteractive={false} position="bottom-right" />
      </ReactFlow>
    </div>
  );
}
