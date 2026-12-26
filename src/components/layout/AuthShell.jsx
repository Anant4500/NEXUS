import { Link } from 'react-router-dom';
import { AlertTriangle, CheckCircle2, Lock } from 'lucide-react';
import { Logo } from '@/components/ui/Logo';
import { ThemeToggle } from '@/components/ui/ThemeToggle';

/**
 * What the platform actually does, stated as capabilities rather than claims.
 * Set as a numbered index — it reads as a contents page, which suits the
 * editorial voice and avoids a row of decorative feature icons.
 */
const CAPABILITIES = [
  ['01', 'Case & evidence', 'Custody chains, review status, source records.'],
  ['02', 'Link analysis', 'Entities and relationships, each carrying its provenance.'],
  ['03', 'Geospatial & temporal', 'Locations, movement, and the network replayed over time.'],
  ['04', 'Reporting', 'Court-ready documents with a verifiable digest.'],
];

const FADE = 'radial-gradient(120% 80% at 88% 12%, #000 0%, transparent 62%)';

/** The frame around every page shown before the workspace opens. */
export function AuthShell({ title, description, children }) {
  return (
    <div className="nexus-grain flex min-h-screen bg-ground">
      {/* ── Editorial panel ─────────────────────────────────────────────── */}
      <aside className="relative z-[1] hidden w-[44%] flex-col gap-16 border-r border-line bg-surface p-10 xl:p-14 lg:flex">
        {/* A faint network, drawn once, as the page's only illustration. */}
        <svg
          className="pointer-events-none absolute inset-0 h-full w-full"
          aria-hidden
          style={{ maskImage: FADE, WebkitMaskImage: FADE }}
        >
          <defs>
            <pattern id="nexus-net" width="96" height="96" patternUnits="userSpaceOnUse">
              <path
                d="M16 16 78 40M78 40 36 78M36 78 16 16"
                stroke="currentColor"
                strokeWidth="0.75"
                fill="none"
                className="text-navy-900"
                opacity="0.09"
              />
              <circle cx="16" cy="16" r="2" className="fill-navy-900" opacity="0.11" />
              <circle cx="78" cy="40" r="1.6" className="fill-navy-900" opacity="0.08" />
              <circle cx="36" cy="78" r="1.6" className="fill-navy-900" opacity="0.08" />
            </pattern>
          </defs>
          <rect width="100%" height="100%" fill="url(#nexus-net)" />
        </svg>

        <Link to="/" aria-label="NEXUS, to the home page" className="relative w-fit">
          <Logo withTagline />
        </Link>

        <div className="relative max-w-lg">
          <h1 className="font-display text-[40px] leading-[1.08] tracking-[-0.015em] text-navy-900 xl:text-[46px]">
            Connect the dots across cases, evidence and networks.
          </h1>
          <p className="mt-5 max-w-md text-[13.5px] leading-relaxed text-navy-500">
            A single workspace for investigation teams. Every relationship it draws carries the source record behind
            it — nothing is asserted that cannot be shown.
          </p>

          <ul className="mt-10 divide-y divide-line-soft border-y border-line-soft">
            {CAPABILITIES.map(([n, name, text]) => (
              <li key={n} className="flex items-baseline gap-5 py-3.5">
                <span className="figure w-6 shrink-0 text-[11px] text-navy-300">{n}</span>
                <span className="min-w-0">
                  <span className="block text-[13px] font-medium text-navy-800">{name}</span>
                  <span className="mt-0.5 block text-[12px] leading-relaxed text-navy-400">{text}</span>
                </span>
              </li>
            ))}
          </ul>
        </div>
      </aside>

      {/* ── Form panel ──────────────────────────────────────────────────── */}
      <main className="relative z-[1] flex flex-1 flex-col px-6 py-8 sm:px-10">
        <div className="flex items-center justify-between">
          <Link to="/" aria-label="NEXUS, to the home page" className="lg:hidden">
            <Logo />
          </Link>
          <ThemeToggle className="ml-auto" />
        </div>

        <div className="flex flex-1 items-center justify-center">
          <div className="w-full max-w-[380px]">
            <p className="label-micro text-navy-400">Investigation Intelligence Platform</p>
            <h2 className="mt-2.5 font-display text-[30px] leading-tight text-navy-900">{title}</h2>
            {description && <p className="mt-2 text-[13px] leading-relaxed text-navy-400">{description}</p>}

            {children}

            <p className="mt-8 flex items-center justify-center gap-1.5 text-[11px] text-navy-300">
              <Lock className="h-3 w-3" aria-hidden />
              Authorised users only. Activity is recorded.
            </p>
          </div>
        </div>
      </main>
    </div>
  );
}

/* The semantic data tokens stay legible on both the light and dark ground. */
const TONES = {
  error: [AlertTriangle, 'rose'],
  success: [CheckCircle2, 'emerald'],
};

/** A message above a form. */
export function FormNotice({ tone = 'error', children }) {
  if (!children) return null;
  const [Icon, hue] = TONES[tone];
  return (
    <div role={tone === 'error' ? 'alert' : 'status'} className="flex items-start gap-2.5 rounded-md border p-3" style={{ background: `var(--data-${hue}-soft)`, borderColor: `var(--data-${hue})`, color: `var(--data-${hue})` }}>
      <Icon className="mt-0.5 h-3.5 w-3.5 shrink-0" aria-hidden />
      <p className="text-[12px] leading-relaxed">{children}</p>
    </div>
  );
}
