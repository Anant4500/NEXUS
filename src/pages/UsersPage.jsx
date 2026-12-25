import { useState } from 'react';
import { Check, Copy, UserPlus, X } from 'lucide-react';
import { Badge } from '@/components/ui/Badge';
import { Button } from '@/components/ui/Button';
import { Card, CardHeader } from '@/components/ui/Card';
import { EmptyState } from '@/components/ui/EmptyState';
import { ErrorState } from '@/components/ui/ErrorState';
import { Input } from '@/components/ui/Input';
import { PageLoader } from '@/components/ui/LoadingState';
import { PageHeader } from '@/components/ui/PageHeader';
import { Select } from '@/components/ui/Select';
import { Table, TBody, Td, Th, THead, Tr } from '@/components/ui/Table';
import { FormNotice } from '@/components/layout/AuthShell';
import { ConfirmDialog } from '@/components/modals/ConfirmDialog';
import { Modal } from '@/components/modals/Modal';
import { useAuth } from '@/context/AuthContext';
import { useToast } from '@/context/ToastContext';
import { useCnaResource } from '@/hooks/useCnaResource';
import { useDocumentTitle } from '@/hooks/useDocumentTitle';
import { userService } from '@/services/v1';
import { formatDateTime, timeAgo } from '@/lib/utils';

const ROLES = [
  { value: 'INVESTIGATOR', label: 'Investigator', does: 'Creates and works on cases' },
  { value: 'ANALYST', label: 'Analyst', does: 'Reads and reviews cases' },
  { value: 'SUPERVISOR', label: 'Supervisor', does: 'Sees every case and can close them' },
  { value: 'ADMIN', label: 'Administrator', does: 'Everything, including managing users' },
];
const roleLabel = (role) => ROLES.find((r) => r.value === role)?.label || role;

const STATUS = {
  ACTIVE: { label: 'Active', variant: 'success' },
  PENDING: { label: 'Waiting', variant: 'warning' },
  DISABLED: { label: 'Switched off', variant: 'neutral' },
};

/** Accounts: approve requests, set roles, switch people on and off. */
export function UsersPage() {
  useDocumentTitle('Users');
  const { user: me } = useAuth();
  const toast = useToast();
  const isAdmin = me.role === 'ADMIN';
  const { data: users, error, loading, reload } = useCnaResource(() => userService.listUsers(), []);
  const [busyId, setBusyId] = useState(null);
  const [adding, setAdding] = useState(false);
  const [issued, setIssued] = useState(null); // { user, temporary_password }
  const [confirm, setConfirm] = useState(null); // { title, message, label, run }

  const act = async (user, work, done) => {
    setBusyId(user.id);
    try {
      const result = await work();
      if (done) toast.success(done);
      await reload();
      return result;
    } catch (err) {
      toast.error(err.message);
      return null;
    } finally {
      setBusyId(null);
      setConfirm(null);
    }
  };

  const change = (user, changes, done) => act(user, () => userService.updateUser(user.id, changes), done);
  const reset = async (user) => {
    const result = await act(user, () => userService.resetPassword(user.id));
    if (result) setIssued(result);
  };

  if (loading && !users) return <PageLoader label="Loading users…" />;
  if (error) return <ErrorState title="Users could not be loaded" description={error.message} onRetry={reload} />;

  const waiting = users.filter((u) => u.status === 'PENDING');
  const accounts = users.filter((u) => u.status !== 'PENDING');

  return (
    <div className="space-y-6">
      <PageHeader
        title="Users"
        description="Who can sign in, and what they can do."
        actions={
          isAdmin && (
            <Button icon={UserPlus} onClick={() => setAdding(true)}>
              Add user
            </Button>
          )
        }
      />

      {waiting.length > 0 && (
        <Card>
          <CardHeader
            title={`Waiting for approval (${waiting.length})`}
            subtitle="These people asked for an account. Approve only those you can identify."
          />
          <ul className="divide-y divide-line-soft">
            {waiting.map((u) => (
              <WaitingRow
                key={u.id}
                user={u}
                canDecide={isAdmin}
                busy={busyId === u.id}
                onApprove={(role) => change(u, { is_active: true, role }, `${u.name} can sign in now`)}
                onReject={() =>
                  setConfirm({
                    title: 'Turn down this request?',
                    message: `The request from ${u.name} (${u.email}) will be removed.`,
                    label: 'Turn down',
                    run: () => act(u, () => userService.rejectRequest(u.id), 'Request removed'),
                  })
                }
              />
            ))}
          </ul>
        </Card>
      )}

      <Card>
        <CardHeader title={`Accounts (${accounts.length})`} />
        {accounts.length === 0 ? (
          <EmptyState title="No accounts yet" compact />
        ) : (
          <Table>
            <THead>
              <tr>
                <Th>Name</Th>
                <Th>Role</Th>
                <Th>Status</Th>
                <Th>Last sign-in</Th>
                {isAdmin && <Th className="text-right">Actions</Th>}
              </tr>
            </THead>
            <TBody>
              {accounts.map((u) => {
                const self = u.id === me.id;
                return (
                  <Tr key={u.id}>
                    <Td>
                      <span className="block font-medium text-navy-900">
                        {u.name}
                        {self && <span className="ml-1.5 font-normal text-navy-400">(you)</span>}
                      </span>
                      <span className="block text-[12px] text-navy-400">{u.email}</span>
                    </Td>
                    <Td>
                      {isAdmin && !self ? (
                        <Select
                          aria-label={`Role of ${u.name}`}
                          className="min-w-[7.75rem]"
                          value={u.role}
                          disabled={busyId === u.id}
                          options={ROLES}
                          onChange={(e) => change(u, { role: e.target.value }, `${u.name} is now ${roleLabel(e.target.value)}`)}
                        />
                      ) : (
                        roleLabel(u.role)
                      )}
                    </Td>
                    <Td>
                      <Badge variant={STATUS[u.status].variant} dot>
                        {STATUS[u.status].label}
                      </Badge>
                    </Td>
                    <Td
                      className="whitespace-nowrap text-navy-400"
                      title={u.last_login_at ? formatDateTime(u.last_login_at) : undefined}
                    >
                      {u.last_login_at ? timeAgo(u.last_login_at) : 'Never'}
                    </Td>
                    {isAdmin && (
                      <Td className="text-right">
                        {!self && (
                          <div className="flex justify-end gap-2">
                            <Button
                              size="sm"
                              variant="outline"
                              disabled={busyId === u.id}
                              onClick={() =>
                                setConfirm({
                                  title: 'Issue a new password?',
                                  message: `${u.name} will be signed out and the old password will stop working.`,
                                  label: 'Issue password',
                                  run: () => reset(u),
                                })
                              }
                            >
                              New password
                            </Button>
                            {u.status === 'ACTIVE' ? (
                              <Button
                                size="sm"
                                variant="outline"
                                disabled={busyId === u.id}
                                onClick={() =>
                                  setConfirm({
                                    title: 'Switch off this account?',
                                    message: `${u.name} will be signed out at once and cannot sign in again until you switch the account back on.`,
                                    label: 'Switch off',
                                    run: () => change(u, { is_active: false }, `${u.name} can no longer sign in`),
                                  })
                                }
                              >
                                Switch off
                              </Button>
                            ) : (
                              <Button
                                size="sm"
                                variant="outline"
                                disabled={busyId === u.id}
                                onClick={() => change(u, { is_active: true }, `${u.name} can sign in again`)}
                              >
                                Switch on
                              </Button>
                            )}
                          </div>
                        )}
                      </Td>
                    )}
                  </Tr>
                );
              })}
            </TBody>
          </Table>
        )}
      </Card>

      <AddUserModal
        open={adding}
        onClose={() => setAdding(false)}
        onCreated={(result) => {
          setAdding(false);
          setIssued(result);
          reload();
        }}
      />
      <IssuedPasswordModal issued={issued} onClose={() => setIssued(null)} />
      <ConfirmDialog
        open={Boolean(confirm)}
        onClose={() => setConfirm(null)}
        onConfirm={confirm?.run}
        title={confirm?.title}
        message={confirm?.message}
        confirmLabel={confirm?.label}
        loading={busyId !== null}
      />
    </div>
  );
}

function WaitingRow({ user, canDecide, busy, onApprove, onReject }) {
  const [role, setRole] = useState('INVESTIGATOR');
  return (
    <li className="flex flex-wrap items-center justify-between gap-3 px-5 py-3">
      <div className="min-w-0">
        <p className="text-[13px] font-medium text-navy-900">{user.name}</p>
        <p className="text-[12px] text-navy-400">
          {user.email} · asked {formatDateTime(user.created_at)}
        </p>
      </div>
      {canDecide && (
        <div className="flex items-center gap-2">
          <Select
            aria-label={`Role for ${user.name}`}
            className="min-w-[7.75rem]"
            value={role}
            options={ROLES}
            onChange={(e) => setRole(e.target.value)}
          />
          <Button icon={Check} loading={busy} onClick={() => onApprove(role)}>
            Approve
          </Button>
          <Button icon={X} variant="outline" disabled={busy} onClick={onReject}>
            Turn down
          </Button>
        </div>
      )}
    </li>
  );
}

const EMPTY = { name: '', email: '', role: 'INVESTIGATOR', officer_id: '' };

function AddUserModal({ open, onClose, onCreated }) {
  const [form, setForm] = useState(EMPTY);
  const [error, setError] = useState('');
  const [saving, setSaving] = useState(false);
  const field = (key) => ({
    value: form[key],
    onChange: (e) => setForm((f) => ({ ...f, [key]: e.target.value })),
  });

  const close = () => {
    setForm(EMPTY);
    setError('');
    onClose();
  };

  const save = async (e) => {
    e.preventDefault();
    setError('');
    setSaving(true);
    try {
      const result = await userService.createUser({ ...form, officer_id: form.officer_id.trim() || null });
      setForm(EMPTY);
      onCreated(result);
    } catch (err) {
      setError(err.code === 'VALIDATION_ERROR' ? 'Enter a full name and a valid email address.' : err.message);
    } finally {
      setSaving(false);
    }
  };

  return (
    <Modal
      open={open}
      onClose={close}
      title="Add user"
      description="They get a temporary password and choose their own when they first sign in."
      footer={
        <>
          <Button variant="outline" onClick={close}>
            Cancel
          </Button>
          <Button type="submit" form="add-user" loading={saving}>
            Add user
          </Button>
        </>
      }
    >
      <form id="add-user" onSubmit={save} className="space-y-4" noValidate>
        <FormNotice>{error}</FormNotice>
        <Input label="Full name" autoFocus {...field('name')} />
        <Input label="Email" type="email" {...field('email')} />
        <Select
          label="Role"
          options={ROLES}
          hint={ROLES.find((r) => r.value === form.role).does}
          {...field('role')}
        />
        <Input label="Officer ID (optional)" {...field('officer_id')} />
      </form>
    </Modal>
  );
}

function IssuedPasswordModal({ issued, onClose }) {
  const toast = useToast();
  if (!issued) return null;
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(issued.temporary_password);
      toast.success('Password copied');
    } catch {
      toast.warning('Copying is blocked. Select the password and copy it yourself.');
    }
  };
  return (
    <Modal
      open
      onClose={onClose}
      size="sm"
      title="Temporary password"
      description={`For ${issued.user.name} (${issued.user.email})`}
      footer={<Button onClick={onClose}>Done</Button>}
    >
      <div className="flex items-center justify-between gap-3 rounded-md border border-line bg-slate-50 px-3 py-2.5">
        <code className="select-all font-mono text-[14px] text-navy-900">{issued.temporary_password}</code>
        <Button size="sm" variant="outline" icon={Copy} onClick={copy}>
          Copy
        </Button>
      </div>
      <p className="mt-3 text-[12.5px] leading-relaxed text-navy-500">
        Give it to them in person or by phone. It is shown only once; they will choose their own password when they sign
        in.
      </p>
    </Modal>
  );
}
