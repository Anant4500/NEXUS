import { useEffect, useRef, useState } from 'react';
import { cn } from '@/lib/utils';

const KINDS = [
  ['person', 'People'],
  ['phone', 'Phone numbers'],
  ['place', 'Places'],
  ['vehicle', 'Vehicle numbers'],
  ['account', 'Bank accounts'],
  ['company', 'Companies'],
];

const ICONS = {
  person: (
    <>
      <circle cx="12" cy="8" r="3.6" />
      <path d="M5 20c.6-4 3.4-6 7-6s6.4 2 7 6" />
    </>
  ),
  phone: (
    <>
      <rect x="7" y="3" width="10" height="18" rx="2" />
      <path d="M11 17.6h2" />
    </>
  ),
  place: (
    <>
      <path d="M12 21s6.5-6 6.5-11a6.5 6.5 0 0 0-13 0c0 5 6.5 11 6.500 11z" />
      <circle cx="12" cy="10" r="2.3" />
    </>
  ),
  vehicle: (
    <>
      <path d="M3.500 16v-3.500l2-5.500h13l2 5.500V16zM4 12.500h16" />
      <circle cx="7.5" cy="17" r="1.7" />
      <circle cx="16.5" cy="17" r="1.7" />
    </>
  ),
  account: <path d="M4 9.500 12 4l8 5.500zM6 12v5M10 12v5M14 12v5M18 12v5M4 20h16" />,
  company: <path d="M5 21V4h9v17M14 10h5v11M3 21h18M8 8h3M8 12h3M8 16h3" />,
};

/* kind, name, place on a wide board, place on a narrow one (in percent) */
const ITEMS = {
  a1: ['account', '…0001', [27, 48], [50, 33]],
  a2: ['account', '…0002', [9, 24], [17, 20]],
  a3: ['account', '…0003', [9, 72], [83, 20]],
  meghdoot: ['company', 'Meghdoot Traders', [27, 10], [22, 5]],
  kesar: ['company', 'Kesar Enterprises', [27, 87], [78, 5]],
  vikrant: ['person', 'Vikrant Lokhande', [45, 48], [50, 49]],
  sameer: ['person', 'Sameer Katkar', [68, 71], [72, 81]],
  p1: ['phone', '9000022201', [55, 22], [19, 57]],
  p2: ['phone', '9000022202', [74, 42], [45, 69]],
  p9: ['phone', '9000022299', [72, 9], [16, 77]],
  tower: ['place', 'Tower 404-90-7-1', [87, 24], [20, 40]],
  swargate: ['place', 'Swargate', [48, 82], [81, 59]],
  katraj: ['place', 'Katraj', [91, 60], [80, 95]],
  car: ['vehicle', 'MH12QX7788', [88, 87], [38, 92]],
};
const LINKS = [
  ['a1', 'a2', '2,40,000', 'money'],
  ['a2', 'a3', '2,32,000', 'money'],
  ['a3', 'a1', '2,25,000', 'money'],
  ['meghdoot', 'a2', 'owns'],
  ['kesar', 'a3', 'owns'],
  ['vikrant', 'a1', 'owns'],
  ['vikrant', 'p1', 'owns'],
  ['p1', 'p9', 'called'],
  ['p2', 'p1', 'called'],
  ['p1', 'tower', 'was near'],
  ['sameer', 'p2', 'owns'],
  ['vikrant', 'swargate', 'seen at'],
  ['sameer', 'swargate', 'seen at'],
  ['sameer', 'katraj', 'seen at'],
  ['sameer', 'car', 'drove'],
];
const RING = 23; // keeps the lines off the circles

function KindIcon({ kind }) {
  return (
    <i>
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinejoin="round" strokeLinecap="round" aria-hidden="true">
        {ICONS[kind]}
      </svg>
    </i>
  );
}

/** An example network. Choosing a kind keeps it and what it is linked to bright. */
export function EntityGraph() {
  const board = useRef(null);
  const [size, setSize] = useState({ w: 990, h: 466 });
  const [chosen, setChosen] = useState(null);

  useEffect(() => {
    const el = board.current;
    const watch = new ResizeObserver(() => setSize({ w: el.clientWidth, h: el.clientHeight }));
    watch.observe(el);
    return () => watch.disconnect();
  }, []);

  const at = (id) => {
    const [x, y] = ITEMS[id][size.w < 620 ? 3 : 2];
    return [(x / 100) * size.w, (y / 100) * (size.h - 40) + 10];
  };
  const isChosen = (id) => ITEMS[id][0] === chosen;
  const isLit = ([a, b]) => isChosen(a) || isChosen(b);
  const near = new Set(LINKS.filter(isLit).flatMap(([a, b]) => [a, b]));

  return (
    <div className="net">
      <div className="kinds">
        {KINDS.map(([kind, name]) => (
          <button
            key={kind}
            type="button"
            className={kind}
            aria-pressed={chosen === kind}
            onClick={() => setChosen(chosen === kind ? null : kind)}
          >
            <KindIcon kind={kind} />
            <strong>{name}</strong>
          </button>
        ))}
      </div>

      <div
        ref={board}
        className={cn('board', chosen && 'pick')}
        role="img"
        aria-label="An example network: two people connected through phones, a place, a vehicle, and money that returns to the account it started from"
      >
        <svg className="lines">
          <defs>
            <marker id="home-arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="5" markerHeight="5" orient="auto">
              <path d="M0 0L10 5L0 10z" style={{ fill: 'var(--account)', stroke: 'none' }} />
            </marker>
          </defs>
          {LINKS.map((link) => {
            const [a, b, words, money] = link;
            const [x, y] = at(a);
            const [u, v] = at(b);
            const length = Math.hypot(u - x, v - y) || 1;
            const dx = (u - x) / length;
            const dy = (v - y) / length;
            return (
              <g key={a + b} className={cn(isLit(link) && 'on')}>
                <path
                  className={money}
                  markerEnd={money && 'url(#home-arrow)'}
                  d={`M${x + dx * RING} ${y + dy * RING}L${u - dx * (RING + 2)} ${v - dy * (RING + 2)}`}
                />
                <text className={money} x={(x + u) / 2} y={(y + v) / 2 + 4}>
                  {words}
                </text>
              </g>
            );
          })}
        </svg>
        {Object.entries(ITEMS).map(([id, [kind, name]]) => {
          const [left, top] = at(id);
          return (
            <div
              key={id}
              className={cn('dot', kind, isChosen(id) && 'on', !isChosen(id) && near.has(id) && 'near')}
              style={{ left, top }}
            >
              <KindIcon kind={kind} />
              <b className={cn(/\d{4}/.test(name) && 'mono')}>{name}</b>
            </div>
          );
        })}
      </div>
    </div>
  );
}
