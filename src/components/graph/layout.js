import { forceSimulation, forceLink, forceManyBody, forceCollide, forceX, forceY } from 'd3-force';

export const BOX = { width: 190, height: 58 }; // of an EntityNode
const GAP = 18;

/**
 * Where the boxes of a network go, worked out once with d3-force: no
 * animation, and the same data always gives the same picture.
 *
 * The boxes are wide and flat, so the forces work on a square plane that is
 * pressed flat afterwards; that keeps the picture small enough to read. Items
 * without any link would only push the others apart, so they stand in rows
 * below.
 */
export function computeNetworkLayout(entities = [], relationships = []) {
  const known = new Set(entities.map((e) => e.id));
  const links = relationships
    .filter((r) => known.has(r.sourceId) && known.has(r.targetId))
    .map((r) => ({ source: r.sourceId, target: r.targetId, rel: r }));
  const degree = {};
  links.forEach(({ source, target }) => {
    degree[source] = (degree[source] || 0) + 1;
    degree[target] = (degree[target] || 0) + 1;
  });

  const linked = entities.filter((e) => degree[e.id]);
  const side = Math.ceil(Math.sqrt(linked.length)) || 1;
  const nodes = linked.map((e, i) => ({ id: e.id, x: (i % side) * 160, y: Math.floor(i / side) * 160 }));
  forceSimulation(nodes)
    .force('link', forceLink(links).id((d) => d.id).distance(250).strength(0.3))
    .force('charge', forceManyBody().strength(-1100).distanceMax(1200))
    .force('x', forceX(0).strength(0.055))
    .force('y', forceY(0).strength(0.055))
    .force('collide', forceCollide(118).iterations(2))
    .stop()
    .tick(linked.length > 250 ? 150 : 320); // a big case settles well enough sooner

  const at = {};
  nodes.forEach((n) => {
    at[n.id] = { x: n.x, y: n.y * 0.72 };
  });

  const alone = entities.filter((e) => !degree[e.id]);
  const xs = nodes.map((n) => n.x);
  const left = xs.length ? Math.min(...xs) : 0;
  const right = xs.length ? Math.max(...xs) : 0;
  const perRow = Math.max(4, Math.floor((right - left) / (BOX.width + GAP)) + 1);
  const below = nodes.length ? Math.max(...nodes.map((n) => at[n.id].y)) + BOX.height * 2 : 0;
  alone.forEach((e, i) => {
    at[e.id] = {
      x: left + (i % perRow) * (BOX.width + GAP),
      y: below + Math.floor(i / perRow) * (BOX.height + GAP),
    };
  });

  return {
    nodes: entities.map((e) => ({ ...e, ...at[e.id], degree: degree[e.id] || 0 })),
    links: links.map((l) => ({ ...l.rel })),
  };
}