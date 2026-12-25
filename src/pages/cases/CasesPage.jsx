import { useMemo, useState } from 'react';
import { Link, useNavigate, useSearchParams } from 'react-router-dom';
import { FolderKanban, Plus, ServerOff } from 'lucide-react';
import { PageHeader } from '@/components/ui/PageHeader';
import { Button } from '@/components/ui/Button';
import { Modal } from '@/components/modals/Modal';
import { Input, Field } from '@/components/ui/Input';
import { Select } from '@/components/ui/Select';
import { PageLoader } from '@/components/ui/LoadingState';
import { ErrorState } from '@/components/ui/ErrorState';
import { EmptyState } from '@/components/ui/EmptyState';
import { DataTable } from '@/components/tables/DataTable';
import { StatusBadge, PriorityBadge } from '@/components/cases/StatusBadge';
import { useCnaResource } from '@/hooks/useCnaResource';
import { useDocumentTitle } from '@/hooks/useDocumentTitle';
import { caseService, V1Error } from '@/services/v1';
import { useAuth } from '@/context/AuthContext';
import { useToast } from '@/context/ToastContext';
import { formatDateTime } from '@/lib/utils';

const STATUS_OPTIONS = ['ACTIVE', 'OPEN', 'ON_HOLD', 'CLOSED'];
const PRIORITY_OPTIONS = ['LOW', 'MEDIUM', 'HIGH', 'CRITICAL'];

function NewCaseModal({ onClose, onCreated }) {
  const toast = useToast();
  const [form, setForm] = useState({ title: '', case_number: '', status: 'OPEN', priority: 'MEDIUM', description: '' });
  const [saving, setSaving] = useState(false);

  const submit = async (e) => {
    e.preventDefault();
    if (!form.title.trim()) return;
    setSaving(true);
    try {
      const created = await caseService.createCase({
        title: form.title.trim(),
        case_number: form.case_number.trim().toUpperCase() || null,
        status: form.status,
        priority: form.priority,
        description: form.description.trim() || null,
      });
      toast.success(`Case created — ${created.case_number}`);
      onCreated(created);
    } catch (err) {
      toast.error(
        err.code === 'VALIDATION_ERROR'
          ? 'Use a title of at least 3 letters, and a case number like CASE-2026-004.'
          : err.message || 'Could not create case.'
      );
    } finally {
      setSaving(false);
    }
  };

  return (
    <Modal open title="New case" onClose={onClose} size="md">
      <form onSubmit={submit} className="space-y-4">
        <Field label="Title" required>
          <Input
            autoFocus
            value={form.title}
            onChange={(e) => setForm({ ...form, title: e.target.value })}
            placeholder="e.g. Unauthorised vehicle movement — Pune ring road"
          />
        </Field>
        <Input
          label="Case number (optional)"
          value={form.case_number}
          onChange={(e) => setForm({ ...form, case_number: e.target.value })}
          placeholder="CASE-2026-004"
          hint="Leave empty to number it automatically."
        />
        <div className="grid grid-cols-2 gap-4">
          <Field label="Status">
            <Select
              value={form.status}
              onChange={(e) => setForm({ ...form, status: e.target.value })}
              options={STATUS_OPTIONS.map((v) => ({ value: v, label: v }))}
            />
          </Field>
          <Field label="Priority">
            <Select
              value={form.priority}
              onChange={(e) => setForm({ ...form, priority: e.target.value })}
              options={PRIORITY_OPTIONS.map((v) => ({ value: v, label: v }))}
            />
          </Field>
        </div>
        <Field label="Description">
          <Input
            value={form.description}
            onChange={(e) => setForm({ ...form, description: e.target.value })}
            placeholder="Initial working hypothesis or referral summary"
          />
        </Field>
        <div className="flex justify-end gap-2 pt-2">
          <Button type="button" variant="outline" onClick={onClose}>Cancel</Button>
          <Button type="submit" disabled={saving || !form.title.trim()} icon={Plus}>
            {saving ? 'Creating…' : 'Create case'}
          </Button>
        </div>
      </form>
    </Modal>
  );
}

/** The cases the signed-in user can open. `?new=1` opens the new-case form. */
export function CasesPage() {
  useDocumentTitle('Cases');
  const navigate = useNavigate();
  const { data: cases, error, loading, reload } = useCnaResource(() => caseService.listCases(), []);
  const { user } = useAuth();
  const canCreate = user?.role !== 'ANALYST';
  const [params, setParams] = useSearchParams();
  const creating = canCreate && params.get('new') === '1';
  const setCreating = (open) => setParams(open ? { new: '1' } : {}, { replace: true });

  const columns = useMemo(
    () => [
      {
        key: 'case_number',
        header: 'Case',
        render: (c) => (
          <Link to={`/cases/${c.id}`} className="group block min-w-0">
            <span className="figure block text-[11.5px] text-navy-400">{c.case_number}</span>
            <span className="block truncate text-[13px] font-medium text-navy-800 group-hover:text-navy-950">
              {c.title}
            </span>
          </Link>
        ),
      },
      {
        key: 'lead',
        header: 'Lead',
        render: (c) =>
          c.is_synthetic ? (
            <span className="text-[12px] text-navy-300">Demo</span>
          ) : (
            <span className="text-[12.5px] text-navy-700">
              {c.lead_names.join(', ') || 'Nobody'}
              {c.team_size > 1 && <span className="text-navy-400"> +{c.team_size - c.lead_names.length}</span>}
            </span>
          ),
      },
      { key: 'status', header: 'Status', render: (c) => <StatusBadge status={c.status} /> },
      { key: 'priority', header: 'Priority', render: (c) => <PriorityBadge priority={c.priority} /> },
      {
        key: 'entities',
        header: 'Entities',
        className: 'text-right',
        render: (c) => <span className="figure text-[12.5px]">{c.counts.entities}</span>,
      },
      {
        key: 'relationships',
        header: 'Links',
        className: 'text-right',
        render: (c) => <span className="figure text-[12.5px]">{c.counts.relationships}</span>,
      },
      {
        key: 'updated_at',
        header: 'Updated',
        render: (c) => <span className="text-[12px] text-navy-400">{formatDateTime(c.updated_at)}</span>,
      },
    ],
    []
  );

  if (loading && !cases) return <PageLoader label="Loading cases…" />;

  if (error && !cases) {
    if (error instanceof V1Error && error.offline) {
      return (
        <div>
          <PageHeader
            title="Cases"
            description="Live case files served by the platform API."
            actions={<Button variant="outline" icon={ServerOff} onClick={reload}>Retry</Button>}
          />
          <ErrorState
            title="No connection to NEXUS"
            description="NEXUS does not answer at the moment. Try again in a minute."
            onRetry={reload}
          />
        </div>
      );
    }
    return (
      <div>
        <PageHeader title="Cases" description="Live case files served by the platform API." />
        <ErrorState title="Could not load cases" description={error.message} onRetry={reload} />
      </div>
    );
  }

  return (
    <div>
      <PageHeader
        title="Cases"
        description="The cases you can work on. Open one for its evidence, entities, timeline and network."
        actions={
          canCreate && (
            <Button icon={Plus} onClick={() => setCreating(true)}>
              New case
            </Button>
          )
        }
      />

      <DataTable
        columns={columns}
        data={cases || []}
        getRowId={(c) => c.id}
        isLoading={loading}
        error={error}
        onRetry={reload}
        onRowClick={(c) => navigate(`/cases/${c.id}`)}
        emptyIcon={FolderKanban}
        emptyTitle="No cases yet"
        emptyDescription="Create the first case file to start building a network."
        emptyAction={
          canCreate && (
            <Button icon={Plus} onClick={() => setCreating(true)}>
              New case
            </Button>
          )
        }
      />

      {creating && (
        <NewCaseModal
          onClose={() => setCreating(false)}
          onCreated={(c) => navigate(`/cases/${c.id}`, { replace: true })}
        />
      )}
    </div>
  );
}
