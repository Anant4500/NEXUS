/**
 * The sign-in session.
 *
 * The session itself is a cookie that page scripts cannot read; the browser
 * sends it with every request by itself. All the app needs to know is when it
 * has ended, so that every API client reports that in the same way.
 */
const SIGNED_OUT = 'nexus:signed-out';

/** Call from an API client's error handler. Ignores every other failure. */
export function reportIfSignedOut(error) {
  if (error?.response?.status === 401 && error.response.data?.error?.code === 'UNAUTHENTICATED') {
    window.dispatchEvent(new Event(SIGNED_OUT));
  }
}

/** Run `callback` when the session ends. Returns a function that stops listening. */
export function onSignedOut(callback) {
  window.addEventListener(SIGNED_OUT, callback);
  return () => window.removeEventListener(SIGNED_OUT, callback);
}
