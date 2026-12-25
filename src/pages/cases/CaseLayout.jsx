import { createContext, useContext, useEffect, useRef } from 'react';
import { NavLink, Outlet, useLocation, useNavigate, useParams } from 'react-router-dom';
import { Eye, ServerOff } from 'lucide-react';
import { Button } from '@/components/ui/Button';
import { PageLoader } from '@/components/ui/LoadingState';
import { ErrorState } from '@/components/ui/ErrorState';
import { SyntheticBanner } from '@/components/layout/SyntheticBanner';
import { StatusBadge, PriorityBadge } from '@/components/cases/StatusBadge';
import { useAutoRefresh } from '@/hooks/useAutoRefresh';
import { useCnaResource } from '@/hooks/useCnaResource';
import { useDocumentTitle } from '@/hooks/useDocumentTitle';
import { caseService, V1Error } from '@/services/v1';
import { v1CaseTabs } from '@/lib/navigation';
import { formatDateTime, cn } from '@/lib/utils';

export const CaseFileContext = createContext(null);

/** The loaded case file for the route tree under /cases/:caseId. */
export function useCaseFile() {
  return useContext(CaseFileContext);
}

/**
 * Case file shell: loads the case and hands it to every tab through context.
 * It is loaded again on every change of tab and every quarter of a minute:
 * the user and their teammates are changing it all the time.
 */
export function CaseLayout() {
  const { caseId } = useParams();
  const { pathname } = useLocation();
  const navigate = useNavigate();
  const { data: caseFile, error, loading, reload } = useCnaResource(
    () => caseService.getCase(caseId),
    [caseId]
  );
  const tab = pathname.split('/')[3] || '';
  const section = v1CaseTabs.find((t) => t.to && t.to === tab)?.label;
  const lastTab = useRef(tab);
  useEffect(() => {
    if (lastTab.current !== tab) reload();
    lastTab.current = tab;
  }, [tab, reload]);
  useAutoRefresh(reload, 15);
  useDocumentTitle(caseFile ? [caseFile.case_number, section].filter(Boolean).join(' · ') : 'Case');

  if (loading && !caseFile) return <PageLoader label={`Loading case ${caseId}…`} />;

  // Somebody taken off the team while the case is open must not keep seeing it.
  if (error && (!caseFile || error.status === 404)) {
    const offline = error instanceof V1Error && error.offline;
    return (
      <div className="py-10">
        <ErrorState
          title={offline ? 'No connection to NEXUS' : 'Case not available'}
          description={
            offline
              ? 'NEXUS does not answer at the moment. Try again in a minute.'
              : error.status === 404
              ? 'This case does not exist, or you are not on its team.'
              : error.message
          }
          onRetry={reload}
          action={<Button variant="outline" icon={ServerOff} onClick={() => navigate('/cases')}>All cases</Button>}
        />
      </div>
    );
  }

  const c = caseFile;
  return (
    <CaseFileContext.Provider value={{ caseFile: c, caseId, reload }}>
      <div className="space-y-5">
        {c.is_synthetic && <SyntheticBanner />}
        <header className="space-y-2">
          <div className="flex flex-wrap items-center gap-x-3 gap-y-2">
            <span className="figure text-[12px] text-navy-400">{c.case_number}</span>
            <StatusBadge status={c.status} />
            <PriorityBadge priority={c.priority} />
          </div>
          <h1 className="font-display text-[26px] leading-[1.15] text-navy-900">{c.title}</h1>
          {c.description && (
            <p className="max-w-3xl text-[13px] leading-relaxed text-navy-400">{c.description}</p>
          )}
          <p className="text-[11.5px] text-navy-300">
            Opened {formatDateTime(c.created_at)}
            {!c.is_synthetic && c.created_by_name && ` by ${c.created_by_name}`}
            {c.lead_names.length > 0 && ` · Led by ${c.lead_names.join(', ')}`}
            {c.team_size > 0 && ` · ${c.team_size} ${c.team_size === 1 ? 'person' : 'people'} on the team`}
          </p>
          {!c.my_access.can_edit && (
            <p className="flex items-center gap-1.5 text-[12px] text-navy-500">
              <Eye className="h-3.5 w-3.5" aria-hidden />
              You can read this case, but not change it.
            </p>
          )}
        </header>

        <nav
          className="flex flex-wrap items-center gap-1 border-b border-line pb-px"
          aria-label="Case tools"
        >
          {v1CaseTabs.map((tab) => (
            <NavLink
              key={tab.to}
              to={`/cases/${c.id}${tab.to ? `/${tab.to}` : ''}`}
              end={tab.end}
              className={({ isActive }) =>
                cn(
                  'border-b-2 px-3 py-2 text-[12.5px] font-medium transition-colors',
                  isActive
                    ? 'border-accent text-navy-900'
                    : 'border-transparent text-navy-400 hover:border-line-strong hover:text-navy-700'
                )
              }
            >
              {tab.label}
            </NavLink>
          ))}
        </nav>

        <Outlet />
      </div>
    </CaseFileContext.Provider>
  );
}
