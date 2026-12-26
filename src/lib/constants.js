import { version } from '../../package.json';
import {
  User,
  Building2,
  Phone,
  Landmark,
  Car,
  MapPin,
  Package,
} from 'lucide-react';

export const APP_NAME = 'NEXUS';
export const APP_VERSION = version;
export const APP_TAGLINE = 'Investigation Intelligence Platform';

/* ---------------- Dashboard activity feed ---------------- */

export const ACTIVITY_TYPES = {
  evidence_added: { label: 'Evidence', icon: 'Upload' },
  entity_match: { label: 'Entity match', icon: 'UserSearch' },
  relationship_detected: { label: 'Relationship', icon: 'Share2' },
  timeline_updated: { label: 'Timeline', icon: 'History' },
  report_generated: { label: 'Report', icon: 'FileText' },
};

export const PRIORITY = {
  critical: { label: 'Critical', variant: 'danger', color: 'var(--data-rose)' },
  high: { label: 'High', variant: 'warning', color: 'var(--data-amber)' },
  medium: { label: 'Medium', variant: 'info', color: 'var(--data-sky)' },
  low: { label: 'Low', variant: 'neutral', color: 'var(--data-neutral)' },
};

/* ---------------- Entities ---------------- */

export const ENTITY_TYPES = {
  person: { label: 'Person', icon: User, color: 'var(--data-teal)' },
  organization: { label: 'Organization', icon: Building2, color: 'var(--data-violet)' },
  phone_number: { label: 'Phone number', icon: Phone, color: 'var(--data-sky)' },
  bank_account: { label: 'Bank account', icon: Landmark, color: 'var(--data-violet)' },
  vehicle: { label: 'Vehicle', icon: Car, color: 'var(--data-amber)' },
  address: { label: 'Place', icon: MapPin, color: 'var(--data-rose)' },
  asset: { label: 'Asset', icon: Package, color: 'var(--data-neutral)' },
};

/**
 * Identity-resolution status — the outcome of automated identity matching
 * (mock presentation until the backend resolution service exists).
 * Deliberately neutral: NEXUS never labels a person; it tracks matches.
 */
export const ENTITY_RESOLUTION = {
  verified: { label: 'Verified', variant: 'success', color: 'var(--data-teal)' },
  possible_match: { label: 'Possible match', variant: 'warning', color: 'var(--data-amber)' },
  unverified: { label: 'Unverified', variant: 'neutral', color: 'var(--ink-400)' },
};

/* ---------------- Relationships ---------------- */

export const RELATIONSHIP_TYPES = {
  communication: { label: 'Communicated With', color: 'var(--data-sky)' },
  associate: { label: 'Associated With', color: 'var(--data-teal)' },
  financial: { label: 'Transferred', color: 'var(--data-violet)' },
  co_located: { label: 'Visited', color: 'var(--data-rose)' },
  hierarchical: { label: 'Connected To', color: 'var(--ink-700)' },
  family: { label: 'Associated With', color: 'var(--data-amber)' },
  used: { label: 'Used', color: 'var(--data-amber)' },
  mentioned_in: { label: 'Mentioned In', color: 'var(--ink-400)' },
};

/* ---------------- Locations ---------------- */

export const LOCATION_TYPES = {
  crime_scene: { label: 'Crime scene', color: 'var(--data-rose)' },
  surveillance: { label: 'Surveillance post', color: 'var(--data-teal)' },
  residence: { label: 'Residence', color: 'var(--data-sky)' },
  business: { label: 'Business', color: 'var(--data-violet)' },
  transit: { label: 'Transit point', color: 'var(--data-amber)' },
};
