/** What the bell shows: things that happened in the cases of the signed-in person. */
import { request } from './client';

/** Sent when the settings change, so that the bell does not wait for its next look. */
export const ALERTS_CHANGED = 'nexus:alerts-changed';

/** @returns {{ items: Array, unread: number, off: string[] }} newest first */
export function listAlerts() {
  return request('get', '/alerts');
}

/** Everything up to this alert has been looked at. */
export function markSeen(upTo) {
  return request('post', '/alerts/seen', { up_to: upTo });
}

/** @param {string[]} off kinds the person does not want to hear about */
export function chooseAlerts(off) {
  return request('put', '/alerts/settings', { off });
}
