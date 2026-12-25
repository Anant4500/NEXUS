import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { Bell, FileText, Radar, ScrollText, UserPlus, Users } from 'lucide-react';
import { Dropdown } from '@/components/ui/Dropdown';
import { IconButton } from '@/components/ui/Button';
import { useCnaResource } from '@/hooks/useCnaResource';
import { useAutoRefresh } from '@/hooks/useAutoRefresh';
import { alertService } from '@/services/v1';
import { cn, timeAgo } from '@/lib/utils';

const ICON = { files: FileText, analysis: Radar, reports: ScrollText, team: Users, accounts: UserPlus };

/** The list under the bell. `fresh`: ids that were unread when it was opened. */
export function AlertsList({ data, error, fresh = new Set() }) {
  if (!data) {
    return (
      <p className="px-4 py-5 text-[12.5px] text-navy-400">{error ? 'The alerts could not be loaded.' : 'Loading…'}</p>
    );
  }
  if (!data.items.length) {
    return (
      <div className="px-4 py-5">
        <p className="text-[12.5px] font-medium text-navy-700">Nothing new</p>
        <p className="mt-1 text-[11.5px] leading-relaxed text-navy-400">
          You hear about new files, analyses, reports and team changes in the cases you are on.
        </p>
      </div>
    );
  }
  return (
    <ul className="max-h-[min(70vh,460px)] divide-y divide-line-soft overflow-y-auto">
      {data.items.map((a) => {
        const Icon = ICON[a.kind] || Bell;
        const body = (
          <>
            <Icon className="mt-0.5 h-4 w-4 shrink-0 text-navy-300" aria-hidden />
            <span className="min-w-0 flex-1">
              <span className="flex items-start gap-2">
                <span className="min-w-0 flex-1 break-words text-[12.5px] font-medium leading-snug text-navy-800">{a.title}</span>
                {fresh.has(a.id) && <span className="mt-1 h-2 w-2 shrink-0 rounded-full bg-accent" role="img" aria-label="New" />}
              </span>
              {a.detail && <span className="mt-0.5 line-clamp-3 block break-words text-[11.5px] leading-snug text-navy-500">{a.detail}</span>}
              <span className="mt-1 block truncate text-[11px] text-navy-400">
                {[a.case_number, a.case_title, timeAgo(a.at)].filter(Boolean).join(' · ')}
              </span>
            </span>
          </>
        );
        return (
          <li key={a.id}>
            {a.link ? (
              <Link to={a.link} className="flex gap-3 px-4 py-3 transition-colors hover:bg-slate-50">{body}</Link>
            ) : (
              <div className="flex gap-3 px-4 py-3">{body}</div>
            )}
          </li>
        );
      })}
    </ul>
  );
}

export function AlertsBell() {
  const { data, error, reload, setData } = useCnaResource(() => alertService.listAlerts(), []);
  const [fresh, setFresh] = useState(new Set());
  useAutoRefresh(reload, 30);

  useEffect(() => {
    window.addEventListener(alertService.ALERTS_CHANGED, reload);
    return () => window.removeEventListener(alertService.ALERTS_CHANGED, reload);
  }, [reload]);

  const unread = data?.unread || 0;
  // What is on the screen may be half a minute old, so the newest come first.
  const opened = () => reload().then((latest) => show(latest || data));
  const show = (list) => {
    setFresh(new Set((list?.items || []).filter((a) => a.unread).map((a) => a.id)));
    if (!list?.unread) return;
    // Told to the server first: if that fails, they simply stay unread.
    alertService.markSeen(list.items[0].id).then(
      () => setData((d) => d && { ...d, unread: 0, items: d.items.map((a) => ({ ...a, unread: false })) }),
      () => {}
    );
  };

  return (
    <Dropdown
      width={340}
      onOpen={opened}
      trigger={
        <span className="relative inline-flex">
          <IconButton icon={Bell} label={unread ? `Alerts, ${unread} new` : 'Alerts'} variant="outline" />
          {unread > 0 && (
            <span
              className={cn(
                'pointer-events-none absolute -right-1.5 -top-1.5 flex h-4 min-w-4 items-center justify-center rounded-full',
                'bg-accent px-1 text-[10px] font-semibold leading-none text-accent-on'
              )}
              aria-hidden
            >
              {unread > 9 ? '9+' : unread}
            </span>
          )}
        </span>
      }
    >
      <div className="w-[min(340px,calc(100vw-32px))]">
        <p className="border-b border-line-soft px-4 pb-2 pt-1.5 text-[12px] font-semibold text-navy-900">Alerts</p>
        <AlertsList data={data} error={error} fresh={fresh} />
      </div>
    </Dropdown>
  );
}
