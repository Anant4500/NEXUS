import { request } from './v1/client';

/**
 * Signing in and out.
 *
 * The backend checks the password and sets the session cookie. The role is
 * always read from the backend; the client never decides it.
 */

/** @returns {Promise<object>} the signed-in user ({ id, name, email, role, ... }) */
export function login({ email, password }) {
  return request('post', '/auth/login', { email: email.trim(), password });
}

export function logout() {
  return request('post', '/auth/logout');
}

/** The signed-in user, or null when nobody is signed in. */
export async function getSession() {
  try {
    return await request('get', '/auth/me');
  } catch {
    return null;
  }
}

/** What the sign-in page should offer: { signup_enabled }. */
export function getOptions() {
  return request('get', '/auth/options');
}

/** Ask for an account. An administrator has to approve it. */
export function requestAccount({ name, email, password }) {
  return request('post', '/auth/signup', { name: name.trim(), email: email.trim(), password });
}

export function changePassword({ current, next }) {
  return request('post', '/auth/password', { current_password: current, new_password: next });
}
