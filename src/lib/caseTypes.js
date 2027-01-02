/**
 * Mappings between the platform API's v1 vocabulary and the existing
 * visualization constants (ENTITY_TYPES / RELATIONSHIP_TYPES).
 *
 * The API owns the canonical names; these maps only pick the closest existing
 * visual treatment so the graph renders with the established palette.
 */
import { words } from './utils';

export const V1_ENTITY_TYPE_KEYS = {
  person: 'person',
  organization: 'organization',
  vehicle: 'vehicle',
  location: 'address',
  phone: 'phone_number',
  account: 'bank_account',
  case_reference: 'asset',
  other: 'asset',
};

/** The API's entity types in words. The order is that of the graph's filter. */
export const ENTITY_TYPE_LABEL = {
  person: 'Person',
  organization: 'Organization',
  vehicle: 'Vehicle',
  location: 'Location',
  phone: 'Phone',
  account: 'Account',
  case_reference: 'Case ref',
  other: 'Other',
};

export const V1_RELATIONSHIP_CATEGORY = {
  ASSOCIATED_WITH: 'associate',
  CONNECTED_TO: 'hierarchical',
  OWNS: 'hierarchical',
  USED: 'used',
  CALLED: 'communication',
  MESSAGED: 'communication',
  LOCATED_AT: 'co_located',
  TRANSFERRED_TO: 'financial',
  MENTIONED_IN: 'mentioned_in',
};

/** v1 entity row -> node shape expected by NetworkGraph/EntityNode. */
export function toGraphNode(entity, degree = 0) {
  return {
    id: entity.id,
    name: entity.canonical_name,
    type: V1_ENTITY_TYPE_KEYS[entity.entity_type || entity.type] || 'asset',
    connections: degree,
    apiType: entity.entity_type || entity.type,
    aliases: entity.aliases || [],
  };
}

/** v1 relationship row -> edge shape expected by NetworkGraph. */
export function toGraphEdge(rel) {
  // How many calls, transfers or sightings the link stands for. Two files can
  // list the same ones, so the largest count is used and never the sum.
  const count = Math.max(0, ...(rel.metadata?.records || []).map((r) => r.count));
  return {
    id: rel.id,
    sourceId: rel.source_entity_id,
    targetId: rel.target_entity_id,
    type: V1_RELATIONSHIP_CATEGORY[rel.relationship_type] || 'associate',
    label: count > 1 ? `${words(rel.relationship_type)} ×${count}` : words(rel.relationship_type),
    strength: 50 + Math.min(150, 25 * Math.log2(count || 1)),
    confidence: rel.confidence,
    metadata: rel.metadata,
  };
}

/** Case status -> badge tone. */
export const CASE_STATUS_TONE = {
  ACTIVE: 'info',
  OPEN: 'teal',
  ON_HOLD: 'warning',
  CLOSED: 'neutral',
  ARCHIVED: 'neutral',
  INVESTIGATING: 'info',
};

export const CASE_PRIORITY_TONE = {
  CRITICAL: 'danger',
  HIGH: 'warning',
  MEDIUM: 'info',
  LOW: 'neutral',
};
