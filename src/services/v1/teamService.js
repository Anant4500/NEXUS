/** The team on a case. The backend decides who may change it. */
import { request } from './client';

export const listTeam = (caseId) => request('get', `/cases/${caseId}/team`);

/** Accounts that could be added, matching every word of `query`. */
export const findPeople = (caseId, query) =>
  request('get', `/cases/${caseId}/team/people`, null, { params: { q: query } });

export const addMember = (caseId, userId, teamRole = 'MEMBER') =>
  request('post', `/cases/${caseId}/team`, { user_id: userId, team_role: teamRole });

/** @param {'LEAD' | 'MEMBER'} teamRole */
export const setTeamRole = (caseId, userId, teamRole) =>
  request('patch', `/cases/${caseId}/team/${userId}`, { team_role: teamRole });

/** Remove someone, or leave the case yourself. */
export const removeMember = (caseId, userId) => request('delete', `/cases/${caseId}/team/${userId}`);
