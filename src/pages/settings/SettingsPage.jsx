import { useState } from 'react';
import { User, ShieldCheck, SlidersHorizontal, Bell } from 'lucide-react';
import { PageHeader } from '@/components/ui/PageHeader';
import { Card, CardHeader, CardBody } from '@/components/ui/Card';
import { Tabs } from '@/components/ui/Tabs';
import { Select } from '@/components/ui/Select';
import { Button } from '@/components/ui/Button';
import { ThemeToggle } from '@/components/ui/ThemeToggle';
import { ChangePasswordForm } from '@/components/account/ChangePasswordForm';
import { useTheme } from '@/context/ThemeContext';
import { useAuth } from '@/context/AuthContext';
import { useToast } from '@/context/ToastContext';
import { useDocumentTitle } from '@/hooks/useDocumentTitle';
import { storage } from '@/lib/storage';
import { cn } from '@/lib/utils';

const PREFS_KEY = 'nexus.preferences';

function loadPrefs() {
  try {
    return { defaultLanding: '/dashboard', pageSize: '8', collapsedSidebar: false, notifyEvidence: true, notifyContradictions: true, notifyMatches: true, ...JSON.parse(storage.getItem(PREFS_KEY)) };
  } catch {
    return { defaultLanding: '/dashboard', pageSize: '8', collapsedSidebar: false, notifyEvidence: true, notifyContradictions: true, notifyMatches: true };
  }
}

function Switch({ checked, onChange, label }) {
  return (
    <button
      type="button"
      role="switch"
      aria-checked={checked}
      aria-label={label}
      onClick={() => onChange(!checked)}
      className={cn(
        'relative h-6 w-11 shrink-0 rounded-full transition-colors',
        checked ? 'bg-teal-600' : 'bg-slate-300'
      )}
    >
      <span
        className={cn(
          'absolute top-0.5 h-5 w-5 rounded-full bg-white shadow transition-transform',
          checked ? 'translate-x-[22px]' : 'translate-x-0.5'
        )}
      />
    </button>
  );
}

export function SettingsPage() {
  useDocumentTitle('Settings');
  const { user } = useAuth();
  const toast = useToast();
  const { theme: themeName } = useTheme();

  const [tab, setTab] = useState('profile');
  const [prefs, setPrefs] = useState(loadPrefs);

  const savePrefs = () => {
    storage.setItem(PREFS_KEY, JSON.stringify(prefs));
    toast.success('Preferences saved', 'Applied to this device.');
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title="Settings"
        description="Your account, password and workspace preferences."
      />

      <Tabs
        value={tab}
        onChange={setTab}
        tabs={[
          { id: 'profile', label: 'Profile', icon: User },
          { id: 'security', label: 'Security', icon: ShieldCheck },
          { id: 'notifications', label: 'Notifications', icon: Bell },
          { id: 'preferences', label: 'Interface', icon: SlidersHorizontal },
        ]}
      />

      {tab === 'profile' && (
        <Card className="max-w-2xl">
          <CardHeader title="Profile" subtitle="An administrator can correct these details." />
          <CardBody>
            <dl className="grid grid-cols-1 gap-4 sm:grid-cols-2">
              {[
                ['Full name', user?.name],
                ['Email', user?.email],
                ['Role', user?.role],
                ['Officer ID', user?.officer_id || 'Not set'],
              ].map(([label, value]) => (
                <div key={label}>
                  <dt className="label-micro text-navy-500">{label}</dt>
                  <dd className="mt-1 text-[13px] text-navy-900">{value}</dd>
                </div>
              ))}
            </dl>
          </CardBody>
        </Card>
      )}

      {tab === 'security' && (
        <Card className="max-w-2xl">
          <CardHeader title="Change password" subtitle="You will be signed out on every other device." />
          <CardBody>
            <ChangePasswordForm onChanged={() => toast.success('Password changed')} />
          </CardBody>
        </Card>
      )}

      {tab === 'notifications' && (
        <Card className="max-w-2xl">
          <CardHeader title="Notifications" subtitle="Choose which case events notify you. Stored per device in this build." />
          <CardBody className="space-y-3">
            {[
              { key: 'notifyEvidence', label: 'Evidence processed', detail: 'When an uploaded file finishes processing.' },
              { key: 'notifyContradictions', label: 'Contradictions detected', detail: 'When conflicting evidence affects a relationship.' },
              { key: 'notifyMatches', label: 'Entity matches to review', detail: 'When a possible identity match needs analyst review.' },
            ].map((row) => (
              <div key={row.key} className="flex items-center justify-between rounded-lg border border-slate-200 p-3.5">
                <div>
                  <p className="text-[13px] font-medium text-navy-700">{row.label}</p>
                  <p className="text-xs text-navy-400">{row.detail}</p>
                </div>
                <Switch
                  label={row.label}
                  checked={prefs[row.key] !== false}
                  onChange={(v) => setPrefs({ ...prefs, [row.key]: v })}
                />
              </div>
            ))}
            <Button onClick={savePrefs}>Save preferences</Button>
          </CardBody>
        </Card>
      )}

      {tab === 'preferences' && (
        <div className="max-w-2xl space-y-5">
        <Card>
          <CardHeader
            title="Appearance"
            subtitle="Applies immediately and is remembered on this device. “System” keeps following the operating system."
          />
          <CardBody>
            <div className="flex flex-wrap items-center justify-between gap-4">
              <div>
                <p className="text-[13px] font-medium text-navy-700">Theme</p>
                <p className="mt-0.5 text-[12px] text-navy-400">
                  Currently showing the {themeName} theme.
                </p>
              </div>
              <ThemeToggle />
            </div>
          </CardBody>
        </Card>

        <Card>
          <CardHeader title="Workspace preferences" subtitle="Stored per device." />
          <CardBody className="space-y-5">
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
              <Select
                label="Default landing page"
                value={prefs.defaultLanding}
                onChange={(e) => setPrefs({ ...prefs, defaultLanding: e.target.value })}
                options={[
                  { value: '/dashboard', label: 'Dashboard' },
                  { value: '/cases', label: 'Cases' },
                ]}
              />
              <Select
                label="Rows per page"
                value={prefs.pageSize}
                onChange={(e) => setPrefs({ ...prefs, pageSize: e.target.value })}
                options={[
                  { value: '8', label: '8 rows' },
                  { value: '15', label: '15 rows' },
                  { value: '25', label: '25 rows' },
                ]}
              />
            </div>
            <div className="flex items-center justify-between rounded-lg border border-slate-200 p-3.5">
              <div>
                <p className="text-[13px] font-medium text-navy-700">Start with sidebar collapsed</p>
                <p className="text-xs text-navy-400">Applies on next page load on desktop.</p>
              </div>
              <Switch
                label="Start with sidebar collapsed"
                checked={prefs.collapsedSidebar}
                onChange={(v) => setPrefs({ ...prefs, collapsedSidebar: v })}
              />
            </div>
            <Button onClick={savePrefs}>Save preferences</Button>
          </CardBody>
        </Card>
        </div>
      )}
    </div>
  );
}
