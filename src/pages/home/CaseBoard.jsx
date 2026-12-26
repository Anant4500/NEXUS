import { useCallback, useEffect, useRef } from 'react';
import portrait1 from './images/portrait-1.jpg';
import portrait2 from './images/portrait-2.jpg';
import plate from './images/plate.jpg';
import swargate from './images/swargate.jpg';

const WIDTH = 1440;
const HEIGHT = 730;
const BAR = 70; // the top bar and its line

/* The same invented case as in docs/demo/samples/patterns. "*" marks a value. */
const CALLS = [
  ['03/07', '10:37', '*9000022299', '294 s'],
  ['03/07', '15:37', '9000022202', '246 s'],
  ['04/07', '10:45', '*9000022299', '105 s'],
  ['05/07', '10:45', '*9000022299', '251 s'],
  ['06/07', '09:52', '*9000022299', '236 s'],
  ['06/07', '14:52', '9000022202', '163 s'],
  ['07/07', '09:51', '*9000022299', '283 s'],
  ['08/07', '09:58', '*9000022299', '190 s'],
];
const TRANSFERS = [
  ['02/07', '*…0001', 'to', '…0002', '2,40,000'],
  ['05/07', '…0002', 'to', '…0003', '2,32,000'],
  ['08/07', '…0003', 'to', '*…0001', '2,25,000'],
];

/* From where to where the red lines run. `behind`: passes behind a sheet. */
const THREADS = [
  { from: [352, 550], to: [1010, 126], behind: true },
  { from: [940, 294], to: [1010, 190] },
  { from: [1144, 172], to: [1244, 304] },
  { from: [1246, 406], to: [1174, 590] },
  { from: [738, 586], to: [1244, 360] },
];

function Rows({ rows }) {
  return rows.map((row, i) => (
    <div key={i}>
      {row.map((v, j) => (v[0] === '*' ? <mark key={j}>{v.slice(1)}</mark> : <span key={j}>{v}</span>))}
    </div>
  ));
}

function Threads({ behind = false }) {
  return (
    <svg className={`thread ${behind ? 'behind' : 'over'}`} viewBox={`0 0 ${WIDTH} ${HEIGHT}`} aria-hidden="true">
      {THREADS.map(({ from, to, behind: hidden = false }, i) => (
        <g key={i} style={{ '--d': `${0.5 + i * 0.32}s` }}>
          {hidden === behind && <path pathLength="1" d={`M${from}L${to}`} />}
          {!behind && <circle cx={from[0]} cy={from[1]} r="3.6" />}
          {!behind && <circle cx={to[0]} cy={to[1]} r="3.6" />}
        </g>
      ))}
    </svg>
  );
}

function fit(room) {
  const s = Math.min(
    document.documentElement.clientWidth / WIDTH,
    (window.innerHeight - BAR) / HEIGHT,
    1.25
  );
  room.style.setProperty('--s', s);
}

/**
 * The case board that opens the home page.
 *
 * On a computer it is one picture of fixed size, made to fit the screen below
 * the top bar, so that nothing hides below the edge. On a phone (home.css) the
 * same sheets hang below each other along one line. The two men are invented
 * and drawn; no real person is shown.
 */
export function CaseBoard() {
  const room = useRef(null);

  // Sized as soon as it is on the page, so that it is never seen in the wrong size.
  const hang = useCallback((el) => {
    room.current = el;
    if (el) fit(el);
  }, []);

  useEffect(() => {
    const onResize = () => fit(room.current);
    window.addEventListener('resize', onResize);
    return () => window.removeEventListener('resize', onResize);
  }, []);

  return (
    <div className="wall">
      <div className="room" ref={hang}>
        <div className="stage">
          <Threads behind />
          <h1>
            See how everything
            <br />
            in a criminal case
            <br />
            is connected
          </h1>

          <figure className="vik">
            <div className="sheet print">
              <img src={portrait1} alt="Photocopied portrait with a black strip over the eyes" />
            </div>
            <figcaption>
              <strong>Vikrant Lokhande</strong>
              Owner of the phone 9000022201 and the account …0001
            </figcaption>
          </figure>

          <figure className="cdr">
            <div className="sheet">
              <b>Call detail record</b>
              <small>Subscriber 9000022201, July 2026</small>
              <Rows rows={CALLS} />
            </div>
            <figcaption>The same number every morning.</figcaption>
          </figure>

          <figure className="sam">
            <div className="sheet print">
              <img src={portrait2} alt="Photocopied portrait with a black strip over the eyes" />
            </div>
            <figcaption>
              <strong>Sameer Katkar</strong>
              Phone 9000022202
            </figcaption>
          </figure>

          <figure className="cty">
            <div className="sheet print">
              <img src={swargate} alt="Map of Pune with Swargate marked" />
            </div>
            <figcaption>
              Both were at Swargate on 5 July, 21:15.
              <small>Map © OpenStreetMap contributors</small>
            </figcaption>
          </figure>

          <figure className="car">
            <div className="sheet print">
              <img src={plate} alt="Camera picture of the number plate MH12 QX 7788" />
            </div>
            <figcaption>Seen with Sameer Katkar at the wheel.</figcaption>
          </figure>

          <figure className="bnk">
            <div className="sheet">
              <b>Bank transfers</b>
              <small>July 2026, amounts in rupees</small>
              <Rows rows={TRANSFERS} />
            </div>
            <figcaption>The money comes back to where it began.</figcaption>
          </figure>

          <Threads />
        </div>
      </div>
    </div>
  );
}
