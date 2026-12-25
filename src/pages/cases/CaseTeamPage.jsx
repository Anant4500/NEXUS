import { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { LogOut, Search, UserPlus, Users } from 'lucide-react';
import { Avatar } from '@/components/ui/Avatar';
import { Badge } from '@/components/ui/Badge';
import { Button } from '@/components/ui/Button';
import { Card, CardBody, CardHeader } from '@/components/ui/Card';
import { EmptyState } from '@/components/ui/EmptyState';
import { ErrorState } from '@/components/ui/ErrorState';
import { Input } from '@/components/ui/Input';
import { PageLoader } from '@/components/ui/LoadingState';
import { ConfirmDialog } from '@/components/modals/ConfirmDialog';
import { useAuth } from '@/context/AuthContext';
import { useToast } from '@/context/ToastContext';
import { useAutoRefresh } from '@/hooks/useAutoRefresh';
import { useCnaResource } from '@/hooks/useCnaResource';
import { describeActivity } from '@/lib/caseActivity';
import { formatDate, formatDateTime, timeAgo } from '@/lib/utils';
import { analysisService, teamService } from '@/services/v1';
import { useCaseFile } from './CaseLayout';

const SHOWN = 25;

/** Who works on this case, and what they have been doing. */
export function CaseTeamPage() {
  const { caseFile: c, reload: reloadCase } = useCaseFile();
  const { user: me } = useAuth();
  const toast = useToast();
  const navigate = useNavigate();
  const canManage = c.my_access.can_manage;

  const team = useCnaResource(() => teamService.listTeam(c.id), [c.id]);
  const activity = useCnaResource(() => analysisService.getCaseAudit(c.id), [c.id]);
  useAutoRefresh(team.reload);
  useAutoRefresh(activity.reload);

  const [busy, setBusy] = useState(false);
  const [confirm, setConfirm] = useState(null); // { title, message, label, run }

  if (c.is_synthetic) {
    return (
      <EmptyState
        icon={Users}
        title="Demonstration cases have no team"
        description="Everyone who is signed in can open them. Create your own case to work with a team."
      />
    );
  }

  const act = async (work, done) => {
    setBusy(true);
    try {
      await work();
      toast.success(done);
      return true;
    } catch (err) {
      toast.error(err.message);
      return false;
    } finally {
      setBusy(false);
      setConfirm(null);
      team.reload();
      activity.reload();
      reloadCase();
    }
  };

  const leave = async () => {
    setBusy(true);
    try {
      await teamService.removeMember(c.id, me.id);
      toast.success(`You left ${c.case_number}`);
      navigate('/cases');
    } catch (err) {
      toast.error(err.message);
      setBusy(false);
      setConfirm(null);
    }
  };

  if (team.loading && !team.data) return <PageLoader label="Loading the team…" />;
  if (team.error && !team.data) {
    return <ErrorState title="The team could not be loaded" description={team.error.message} onRetry={team.reload} />;
  }

  const members = team.data || [];
  const leads = members.filter((m) => m.team_role === 'LEAD').length;
  const events = describeActivity(activity.data?.entries).slice(0, SHOWN);

  return (
    <div className="grid items-start gap-5 lg:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]">
      <div className="space-y-5">
        <Card>
          <CardHeader
            title={`Team (${members.length})`}
            subtitle="Only these people, supervisors and administrators can see this case."
          />
          <ul className="divide-y divide-line-soft">
            {members.map((m) => {
              const self = m.user_id === me.id;
              const lead = m.team_role === 'LEAD';
              const onlyLead = lead && leads === 1; // must hand over before stepping down
              return (
                <li key={m.user_id} className="flex flex-wrap items-center gap-x-3 gap-y-2 px-5 py-3">
                  <Avatar name={m.name} size="sm" />
                  <div className="min-w-0 flex-1 basis-48">
                    <p className="flex flex-wrap items-center gap-1.5 text-[13px] font-medium text-navy-900">
                      {m.name}
                      {self && <span className="font-normal text-navy-400">(you)</span>}
                      <Badge variant={lead ? 'teal' : 'neutral'}>{lead ? 'Lead' : 'Member'}</Badge>
                      {m.account_role === 'ANALYST' && <Badge variant="neutral">Read only</Badge>}
                      {m.account_status !== 'ACTIVE' && <Badge variant="warning">Cannot sign in</Badge>}
                    </p>
                    <p className="text-[12px] text-navy-400">
                      {m.officer_id ? `${m.officer_id} · ` : ''}
                      {m.email} · since {formatDate(m.added_at)}
                    </p>
                  </div>
                  <div className="flex gap-2">
                    {canManage && !onlyLead && (lead || m.account_role !== 'ANALYST') && (
                      <Button
                        size="sm"
                        variant="outline"
                        disabled={busy}
                        onClick={() =>
                          act(
                            () => teamService.setTeamRole(c.id, m.user_id, lead ? 'MEMBER' : 'LEAD'),
                            `${m.name} is now ${lead ? 'a member' : 'a lead'}`
                          )
                        }
                      >
                        {lead ? 'Make member' : 'Make lead'}
                      </Button>
                    )}
                    {canManage && !self && !onlyLead && (
                      <Button
                        size="sm"
                        variant="outline"
                        disabled={busy}
                        onClick={() =>
                          setConfirm({
                            title: `Remove ${m.name}?`,
                            message: `${m.name} will no longer see this case. What they uploaded and decided stays in it.`,
                            label: 'Remove',
                            run: () => act(() => teamService.removeMember(c.id, m.user_id), `${m.name} was removed`),
                          })
                        }
                      >
                        Remove
                      </Button>
                    )}
                    {self && !onlyLead && (
                      <Button
                        size="sm"
                        variant="ghost"
                        icon={LogOut}
                        disabled={busy}
                        onClick={() =>
                          setConfirm({
                            title: 'Leave this case?',
                            message: 'You will no longer see it. A lead can add you again.',
                            label: 'Leave case',
                            run: leave,
                          })
                        }
                      >
                        Leave
                      </Button>
                    )}
                  </div>
                </li>
              );
            })}
          </ul>
        </Card>

        {canManage && (
          <AddPeople
            caseId={c.id}
            teamSize={members.length}
            busy={busy}
            onAdd={(person) => act(() => teamService.addMember(c.id, person.id), `${person.name} was added`)}
          />
        )}
      </div>

      <Card>
        <CardHeader title="Recent activity" subtitle="What the team has done in this case." />
        {events.length === 0 ? (
          <EmptyState compact title={activity.error ? 'Activity could not be loaded' : 'Nothing yet'} />
        ) : (
          <ul className="divide-y divide-line-soft">
            {events.map((e) => (
              <li key={e.id} className="px-5 py-2.5 text-[12.5px] leading-relaxed text-navy-500">
                <span className="font-medium text-navy-900">{e.who}</span> {e.what}
                <span className="block text-[11px] text-navy-300" title={formatDateTime(e.when)}>
                  {timeAgo(e.when)}
                </span>
              </li>
            ))}
          </ul>
        )}
      </Card>

      <ConfirmDialog
        open={Boolean(confirm)}
        onClose={() => setConfirm(null)}
        onConfirm={confirm?.run}
        title={confirm?.title}
        message={confirm?.message}
        confirmLabel={confirm?.label}
        loading={busy}
      />
    </div>
  );
}

function AddPeople({ caseId, teamSize, busy, onAdd }) {
  const [query, setQuery] = useState('');
  const [search, setSearch] = useState('');
  useEffect(() => {
    const timer = setTimeout(() => setSearch(query.trim()), 250);
    return () => clearTimeout(timer);
  }, [query]);

  // Changing the team changes who can still be added.
  const { data: people, error } = useCnaResource(
    () => teamService.findPeople(caseId, search),
    [caseId, search, teamSize]
  );

  return (
    <Card>
      <CardHeader title="Add people" subtitle="They see the case as soon as you add them." />
      <CardBody className="space-y-3">
        <Input
          icon={Search}
          aria-label="Search people"
          placeholder="Name, email or officer ID"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
        />
        {error && <p className="text-[12.5px] text-rose-600">{error.message}</p>}
        {people?.length === 0 && (
          <p className="text-[12.5px] text-navy-400">
            {search
              ? 'Nobody else matches. People need a NEXUS account before they can join a case.'
              : 'Everyone with an account is already on this case.'}
          </p>
        )}
        {people?.length > 0 && (
          <ul className="divide-y divide-line-soft">
            {people.map((p) => (
              <li key={p.id} className="flex items-center gap-3 py-2">
                <Avatar name={p.name} size="sm" />
                <div className="min-w-0 flex-1">
                  <p className="truncate text-[13px] font-medium text-navy-900">{p.name}</p>
                  <p className="truncate text-[12px] text-navy-400">
                    {p.officer_id ? `${p.officer_id} · ` : ''}
                    {p.email}
                    {p.role === 'ANALYST' ? ' · read only' : ''}
                  </p>
                </div>
                <Button size="sm" icon={UserPlus} disabled={busy} onClick={() => onAdd(p)}>
                  Add
                </Button>
              </li>
            ))}
          </ul>
        )}
      </CardBody>
    </Card>
  );
}
