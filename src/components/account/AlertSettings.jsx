import { Card, CardHeader, CardBody } from '@/components/ui/Card';
import { ErrorState } from '@/components/ui/ErrorState';
import { useAuth } from '@/context/AuthContext';
import { useToast } from '@/context/ToastContext';
import { useCnaResource } from '@/hooks/useCnaResource';
import { alertService } from '@/services/v1';
import { cn } from '@/lib/utils';

const KINDS = [
  { id: 'files', label: 'Files', detail: 'A file is ready to review, could not be read, or needs your help with its columns.' },
  { id: 'analysis', label: 'Analysis', detail: 'A teammate ran the analysis, with the number of patterns and contradictions.' },
  { id: 'reports', label: 'Reports', detail: 'A teammate made a PDF report.' },
  { id: 'team', label: 'Team', detail: 'You were added to a case or taken off it, your role changed, or a case was closed.' },
  { id: 'accounts', label: 'New accounts', detail: 'Somebody asks for an account.', roles: ['ADMIN'] },
];

function Switch({ checked, onChange, label }) {
  return (
    <button
      type="button"
      role="switch"
      aria-checked={checked}
      aria-label={label}
      onClick={() => onChange(!checked)}
      className={cn('relative h-6 w-11 shrink-0 rounded-full transition-colors', checked ? 'bg-accent' : 'bg-slate-300')}
    >
      <span
        className={cn(
          'absolute left-0 top-0.5 h-5 w-5 rounded-full bg-white shadow transition-transform',
          checked ? 'translate-x-[22px]' : 'translate-x-0.5'
        )}
      />
    </button>
  );
}

/** Which alerts the bell shows. A switch works at once and on every device. */
export function AlertSettings() {
  const { user } = useAuth();
  const toast = useToast();
  const { data, error, reload, setData } = useCnaResource(() => alertService.listAlerts(), []);

  const change = async (kind, wanted) => {
    const before = data;
    const off = wanted ? data.off.filter((k) => k !== kind) : [...data.off, kind];
    setData({ ...data, off });
    try {
      setData(await alertService.chooseAlerts(off));
      window.dispatchEvent(new Event(alertService.ALERTS_CHANGED));
    } catch (err) {
      setData(before);
      toast.error(err.message || 'The setting could not be saved.');
    }
  };

  return (
    <Card className="max-w-2xl">
      <CardHeader title="Alerts" subtitle="What the bell tells you about the cases you are on. Changes are saved at once." />
      <CardBody className="space-y-3">
        {error && !data && <ErrorState compact title="Could not load the settings" description={error.message} onRetry={reload} />}
        {data &&
          KINDS.filter((k) => !k.roles || k.roles.includes(user?.role)).map((k) => (
            <div key={k.id} className="flex items-center justify-between gap-4 rounded-lg border border-line p-3.5">
              <div>
                <p className="text-[13px] font-medium text-navy-700">{k.label}</p>
                <p className="text-xs text-navy-400">{k.detail}</p>
              </div>
              <Switch label={k.label} checked={!data.off.includes(k.id)} onChange={(v) => change(k.id, v)} />
            </div>
          ))}
      </CardBody>
    </Card>
  );
}
