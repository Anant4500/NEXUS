import { useCallback, useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { X, ChevronLeft, Sparkles } from 'lucide-react';
import { Button } from '@/components/ui/Button';
import { caseService } from '@/services/v1';
import { storage } from '@/lib/storage';

const KEY = 'nexus.demoTour';
export const DEMO_TOUR_EVENT = 'nexus:demo-tour';

/**
 * Guided walkthrough of the real screens, started from the "Demo" button in
 * the top bar. Steps with a `tab` open that tab of one example case.
 */
const STEPS = [
  { label: 'Dashboard', path: '/dashboard', hint: 'All the cases you can work on, with their totals and latest activity.' },
  { label: 'Cases', path: '/cases', hint: 'Open a case or start a new one. Add your colleagues on its Team tab.' },
  { label: 'Documents', tab: 'documents', hint: 'The evidence files of this case. NEXUS reads each file and suggests people, phones, places and links.' },
  { label: 'Review', tab: 'review', hint: 'Accept or reject what was found. Only accepted items become part of the case.' },
  { label: 'Entities', tab: 'entities', hint: 'Every confirmed person, phone, vehicle, account and place in the case.' },
  { label: 'Graph', tab: 'graph', hint: 'How they are connected. Look for key people, groups and links to other cases.' },
  { label: 'Map', tab: 'map', hint: 'The places recorded in the evidence.' },
  { label: 'Timeline', tab: 'timeline', hint: 'What happened, in order.' },
  { label: 'Contradictions', tab: 'contradictions', hint: 'Records that cannot both be right, for an investigator to check.' },
  { label: 'Hypotheses', tab: 'hypotheses', hint: 'Competing explanations side by side, with what supports each one.' },
  { label: 'Impact', tab: 'impact', hint: 'How much the case depends on each piece of evidence.' },
  { label: 'Copilot', tab: 'copilot', hint: 'Ask a question about the case. Every answer names the records behind it.' },
  { label: 'Reports', tab: 'reports', hint: 'Make a PDF report of the case, and open the earlier ones.' },
];

/** The fullest demo case, or the fullest case when there are no demo cases. */
function pickExample(cases) {
  const demo = cases.filter((c) => c.is_synthetic);
  const [best] = [...(demo.length ? demo : cases)].sort((a, b) => b.counts.entities - a.counts.entities);
  return best?.id ?? null;
}

export function DemoModeTour() {
  const navigate = useNavigate();
  const [active, setActive] = useState(() => storage.getItem(KEY) === 'active');
  const [step, setStep] = useState(0);
  const [caseId, setCaseId] = useState(undefined); // undefined: still looking, null: no case

  const stop = useCallback(() => {
    setActive(false);
    storage.setItem(KEY, 'off');
  }, []);

  useEffect(() => {
    const onStart = () => {
      storage.setItem(KEY, 'active');
      setStep(0);
      setCaseId(undefined);
      setActive(true);
    };
    window.addEventListener(DEMO_TOUR_EVENT, onStart);
    return () => window.removeEventListener(DEMO_TOUR_EVENT, onStart);
  }, []);

  useEffect(() => {
    if (!active || caseId !== undefined) return undefined;
    let cancel = false;
    caseService
      .listCases()
      .then((cases) => !cancel && setCaseId(pickExample(cases)))
      .catch(() => !cancel && setCaseId(null));
    return () => {
      cancel = true;
    };
  }, [active, caseId]);

  // Without any case there is nothing to show beyond the general screens.
  const steps = caseId === null ? STEPS.filter((s) => s.path) : STEPS;
  const current = steps[Math.min(step, steps.length - 1)];
  const target = current.path || (caseId ? `/cases/${caseId}/${current.tab}` : null);

  useEffect(() => {
    if (active && target) navigate(target);
  }, [active, target]); // eslint-disable-line react-hooks/exhaustive-deps

  if (!active) return null;

  return (
    <div className="fixed bottom-4 left-4 z-[90] w-[330px] max-w-[calc(100vw-2rem)] rounded-xl border border-teal-200 bg-white p-3.5 shadow-dropdown animate-fade-in">
      <div className="flex items-start justify-between gap-2">
        <p className="flex items-center gap-1.5 text-[11px] font-bold uppercase tracking-[0.14em] text-teal-700">
          <Sparkles className="h-3.5 w-3.5" aria-hidden /> Demo Mode · step {step + 1}/{steps.length}
        </p>
        <button type="button" onClick={stop} aria-label="Exit demo mode" className="rounded p-1 text-navy-300 hover:text-navy-600">
          <X className="h-4 w-4" aria-hidden />
        </button>
      </div>
      <p className="mt-1.5 text-[13.5px] font-semibold text-navy-900">{current.label}</p>
      <p className="mt-1 text-[12px] leading-relaxed text-navy-500">{current.hint}</p>
      <div className="mt-3 flex items-center gap-2">
        <Button variant="outline" size="sm" icon={ChevronLeft} disabled={step === 0} onClick={() => setStep((s) => Math.max(0, s - 1))}>
          Back
        </Button>
        {step < steps.length - 1 ? (
          <Button size="sm" onClick={() => setStep((s) => s + 1)}>
            Next
          </Button>
        ) : (
          <Button size="sm" onClick={stop}>
            Finish tour
          </Button>
        )}
        {!target && <span className="text-[11px] text-navy-300">Loading case…</span>}
      </div>
    </div>
  );
}
