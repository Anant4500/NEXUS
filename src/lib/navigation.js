import { matchPath } from 'react-router-dom';
import { LayoutDashboard, FolderKanban, Bot, Users } from 'lucide-react';

/** Primary navigation. Items with `roles` are shown only to those roles. */
export const mainNav = [
  { to: '/dashboard', label: 'Dashboard', icon: LayoutDashboard, end: true },
  { to: '/cases', label: 'Cases', icon: FolderKanban, end: true },
  { to: '/copilot', label: 'Copilot', icon: Bot, end: true },
  { to: '/users', label: 'Users', icon: Users, end: true, roles: ['SUPERVISOR', 'ADMIN'] },
];

/**
 * Tool tabs inside a live case file (/cases/:caseId). Rendered by the case
 * layout, never by the sidebar — the sidebar answers "where in the app am I",
 * the case answers "where in the case am I".
 */
export const v1CaseTabs = [
  { to: '', label: 'Overview', end: true },
  { to: 'team', label: 'Team' },
  { to: 'documents', label: 'Documents' },
  { to: 'entities', label: 'Entities' },
  { to: 'relationships', label: 'Relationships' },
  { to: 'graph', label: 'Graph' },
  { to: 'timeline', label: 'Timeline' },
  { to: 'map', label: 'Map' },
  { to: 'evidence', label: 'Evidence' },
  { to: 'investigation', label: 'Intelligence' },
  { to: 'hypotheses', label: 'Hypotheses' },
  { to: 'contradictions', label: 'Contradictions' },
  { to: 'gaps', label: 'Gaps' },
  { to: 'impact', label: 'Impact' },
  { to: 'simulation', label: 'Simulation' },
  { to: 'copilot', label: 'Copilot' },
  { to: 'reports', label: 'Reports' },
  { to: 'snapshots', label: 'Snapshots' },
  { to: 'review', label: 'Review' },
];

/** The current section for the top bar: { title, caseId? }. */
export function getPageContext(pathname) {
  const caseId = getActiveV1CaseId(pathname);
  if (caseId) return { title: 'Case file', caseId };
  if (pathname.startsWith('/dashboard')) return { title: 'Dashboard' };
  if (pathname.startsWith('/cases')) return { title: 'Cases' };
  if (pathname.startsWith('/copilot')) return { title: 'Copilot' };
  if (pathname.startsWith('/users')) return { title: 'Users' };
  if (pathname.startsWith('/settings')) return { title: 'Settings' };
  return { title: 'NEXUS' };
}

/** The live platform case id when the path is under /cases/:caseId. */
export function getActiveV1CaseId(pathname) {
  const match =
    matchPath('/cases/:id/*', pathname) || matchPath('/cases/:id', pathname);
  return match?.params.id || null;
}
