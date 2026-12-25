/**
 * The case history in plain words.
 *
 * Only actions a teammate would want to know about are listed; the complete
 * record, including views and system steps, is the audit trail on the
 * Reports tab.
 */
const plural = (n, one, many) => `${n} ${n === 1 ? one : many}`;

const PHRASES = {
  CREATE_CASE: () => 'opened the case',
  CASE_CLOSED: () => 'closed the case',
  DOCUMENT_UPLOADED: (m) => `uploaded ${m.filename}`,
  DOCUMENT_DELETED: (m) => `deleted ${m.filename}`,
  ENTITY_ACCEPTED: (m) => `accepted ${m.name} (${m.type})`,
  ENTITY_REJECTED: (m) => `rejected ${m.name}`,
  ENTITY_MATCH_ACCEPTED: () => 'confirmed that two records are the same',
  ENTITY_MATCH_REJECTED: () => 'decided that two records are different',
  RELATIONSHIP_ACCEPTED: (m) => `accepted a link (${String(m.type || '').toLowerCase().replace(/_/g, ' ')})`,
  RELATIONSHIP_REJECTED: () => 'rejected a link',
  REVIEW_BULK: (m) => `${m.action === 'confirm' ? 'accepted' : 'rejected'} ${plural(m.applied, 'item', 'items')} together`,
  ANALYSIS_RUN: () => 'ran the analysis',
  RECALCULATE: () => 'ran the analysis again',
  HYPOTHESIS_CREATED: () => 'added a hypothesis',
  CASE_SNAPSHOT_CREATED: (m) => `saved version ${m.sequence}`,
  TEAM_MEMBER_ADDED: (m) => `added ${m.name} to the team`,
  TEAM_MEMBER_REMOVED: (m) => `removed ${m.name} from the team`,
  TEAM_MEMBER_LEFT: () => 'left the team',
  TEAM_ROLE_CHANGED: (m) => (m.team_role === 'LEAD' ? `made ${m.name} a lead` : `made ${m.name} a member`),
};

/** Audit entries → [{ id, who, what, when }], newest first. */
export function describeActivity(entries = []) {
  return entries
    .filter((e) => PHRASES[e.action])
    .map((e) => ({
      id: e.id,
      who: e.user || 'NEXUS',
      what: PHRASES[e.action](e.metadata || {}),
      when: e.timestamp,
    }));
}
