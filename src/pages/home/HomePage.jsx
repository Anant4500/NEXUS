import { useEffect, useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import { Logo } from '@/components/ui/Logo';
import { useTheme } from '@/context/ThemeContext';
import { useDocumentTitle } from '@/hooks/useDocumentTitle';
import { CaseBoard } from './CaseBoard';
import { EntityGraph } from './EntityGraph';
import graph from './images/graph.jpg';
import map from './images/map.jpg';
import timeline from './images/timeline.jpg';
import report1 from './images/report-1.jpg';
import report6 from './images/report-6.jpg';
import './home.css';

const CODE = 'https://github.com/Anant4500/NEXUS';

const SECTIONS = [
  ['how', 'How it works'],
  ['finds', 'What it finds'],
  ['inside', 'A look inside'],
  ['about', 'About'],
];

const STEPS = [
  {
    name: 'Upload',
    text: 'Add call lists, bank statements, PDFs, scans and photos, just as they arrived.',
    icon: <path d="M12 15.500V4M7.500 8.500 12 4l4.500 4.500M4 15v4.500h16V15" />,
  },
  {
    name: 'Review',
    text: 'NEXUS lists what it found and where it stands in the file. You accept what is right.',
    icon: <path d="M4 6.500 5.700 8.200 9 4.800M4 16l1.700 1.700L9 14.300M13 6.500h7M13 16h7" />,
  },
  {
    name: 'Analyse',
    text: 'It connects everything you accepted and points out what deserves a closer look.',
    icon: (
      <>
        <circle cx="6" cy="7" r="2.5" />
        <circle cx="18" cy="6" r="2.5" />
        <circle cx="13" cy="18" r="2.5" />
        <path d="M8.500 6.800 15.500 6.200M7.200 9.200 11.700 15.900M17 8.300 14 15.700" />
      </>
    ),
  },
  {
    name: 'Report',
    text: 'Make a PDF in which every statement names the file and the row it comes from.',
    icon: <path d="M6 3h8l4 4v14H6zM14 3v4h4M9 12h6M9 15.500h6M9 8.500h2" />,
  },
];

const SCREENS = [
  {
    name: 'Graph',
    title: 'Everybody and everything in the case',
    text: 'Move the items around, follow a line to the calls and payments behind it, or ask how two people are connected.',
    picture: <img src={graph} alt="The graph of an invented case with 38 people, phones, places and accounts" />,
  },
  {
    name: 'Map',
    title: 'Where the phones were',
    text: 'Mobile towers and other places from the files, with the time of each visit.',
    note: 'Map © OpenStreetMap contributors',
    picture: <img src={map} alt="Mobile towers of an invented case on a map of Pune" />,
  },
  {
    name: 'Timeline',
    title: 'What happened, in order',
    text: 'Calls, payments and sightings from all files in one list. Search it for a number, a name or a place.',
    picture: <img src={timeline} alt="The timeline of an invented case" />,
  },
  {
    name: 'Report',
    title: 'A report you can check',
    text: 'Numbered, kept unchanged, and with the source of every statement.',
    picture: (
      <div className="two">
        <img src={report1} alt="First page of a report" />
        <img src={report6} alt="A page about calls and money in a report" />
      </div>
    ),
  },
];

const ABOUT = [
  ['Made by', 'Anant Patil'],
  ['Web app', 'React, Vite, Tailwind, React Flow, Leaflet'],
  ['Server', 'Python, FastAPI, SQLAlchemy, NetworkX'],
  ['Reading files', 'Tesseract, PyMuPDF'],
  ['Tested with', 'More than 700 automated tests'],
];

function LookInside() {
  const [open, setOpen] = useState(0);
  const tabs = useRef([]);
  const screen = SCREENS[open];

  const onKeyDown = (event) => {
    const step = { ArrowRight: 1, ArrowLeft: -1 }[event.key];
    if (!step) return;
    const next = (open + step + SCREENS.length) % SCREENS.length;
    setOpen(next);
    tabs.current[next].focus();
  };

  return (
    <>
      <div className="tabs" role="tablist" aria-label="Screens of NEXUS" onKeyDown={onKeyDown}>
        {SCREENS.map((s, i) => (
          <button
            key={s.name}
            ref={(el) => (tabs.current[i] = el)}
            type="button"
            role="tab"
            id={`screen-${i}`}
            aria-selected={i === open}
            aria-controls="screen"
            tabIndex={i === open ? 0 : -1}
            onClick={() => setOpen(i)}
          >
            {s.name}
          </button>
        ))}
      </div>
      <figure className="show" role="tabpanel" id="screen" aria-labelledby={`screen-${open}`} key={screen.name}>
        {screen.picture}
        <figcaption>
          <h3>{screen.title}</h3>
          <p>{screen.text}</p>
          {screen.note && <small>{screen.note}</small>}
        </figcaption>
      </figure>
    </>
  );
}

/** What visitors see before they sign in. */
export function HomePage() {
  const { toggle, isDark } = useTheme();
  useDocumentTitle();

  // The next page starts at its top, however far down this one was read.
  useEffect(() => () => window.scrollTo(0, 0), []);

  return (
    <div className="home">
      <header className="bar">
        <div className="wrap">
          <a className="logo" href="#top" aria-label="NEXUS, to the top">
            <Logo />
          </a>
          <nav aria-label="Sections">
            {SECTIONS.map(([id, name]) => (
              <a key={id} href={`#${id}`}>
                {name}
              </a>
            ))}
          </nav>
          <button type="button" className="icon" onClick={toggle} aria-label={isDark ? 'Switch to light theme' : 'Switch to dark theme'}>
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" aria-hidden="true">
              <circle cx="12" cy="12" r="8.5" />
              <path d="M12 3.500a8.500 8.500 0 0 1 0 17z" fill="currentColor" />
            </svg>
          </button>
          <Link className="btn main small" to="/login">
            Sign in
          </Link>
        </div>
      </header>

      <main id="top">
        <CaseBoard />

        <section id="how">
          <div className="wrap">
            <h2>From a pile of files to a report in four steps</h2>
            <ol className="steps">
              {STEPS.map((step, i) => (
                <li key={step.name}>
                  <i>
                    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                      {step.icon}
                    </svg>
                  </i>
                  <h3>
                    <span>{i + 1}</span>
                    {step.name}
                  </h3>
                  <p>{step.text}</p>
                </li>
              ))}
            </ol>
          </div>
        </section>

        <section className="finds" id="finds">
          <div className="wrap">
            <h2>It finds who and what is in the files, and puts it in one picture</h2>
            <p className="under">Choose an entity to see its connections.</p>
            <EntityGraph />
          </div>
        </section>

        <section id="inside">
          <div className="wrap">
            <h2>A look inside</h2>
            <LookInside />
          </div>
        </section>

        <section className="about" id="about">
          <div className="wrap">
            <div>
              <h2>About this project</h2>
              <p className="under">Started as a college team project. I&apos;ve developed it on my own since December 2026.</p>
              <p className="under">Every person, number and case you see here is invented.</p>
              <div className="acts">
                <a className="btn second" href={CODE} target="_blank" rel="noreferrer">
                  See the code on GitHub
                </a>
              </div>
            </div>
            <dl>
              {ABOUT.map(([what, value]) => (
                <div key={what} className="contents">
                  <dt>{what}</dt>
                  <dd>{value}</dd>
                </div>
              ))}
            </dl>
          </div>
        </section>
      </main>

      <footer>
        <div className="wrap">
          <p>NEXUS gives leads to check, not proof.</p>
          <a className="plain" href={CODE} target="_blank" rel="noreferrer">
            GitHub
          </a>
          <Link className="btn main small" to="/login">
            Sign in
          </Link>
        </div>
      </footer>
    </div>
  );
}
