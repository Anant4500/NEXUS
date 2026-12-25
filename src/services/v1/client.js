/**
 * Centralized HTTP client for the platform API (/api/v1).
 *
 * One axios instance for the whole v1 surface:
 *  - the browser sends the session cookie by itself;
 *  - when the session has ended, the app is told and shows the sign-in page;
 *  - normalizes transport failures so UI code can distinguish "backend not
 *    running" from "not allowed" from "validation".
 *
 * The client holds no business logic and no mock data — the case area is
 * live-backed by design, exactly like the analysis section.
 */
import axios from 'axios';
import { reportIfSignedOut } from '@/lib/session';

export const V1_BASE_URL = '/api/v1';

export class V1Error extends Error {
  constructor(message, { status = 0, code, offline = false, unauthenticated = false } = {}) {
    super(message);
    this.name = 'V1Error';
    this.status = status;
    this.code = code;
    this.offline = offline;
    this.unauthenticated = unauthenticated;
  }
}

/**
 * Normalize any axios failure into a V1Error.
 *
 * "Offline" means the platform backend is not reachable: no HTTP response at
 * all, or a 502/503/504 gateway error (what the Vite dev proxy returns when
 * the backend is down). UI code uses that flag to show the honest
 * "start the backend" state.
 */
function toV1Error(error) {
  if (axios.isAxiosError?.(error)) {
    const status = error.response?.status;
    const body = error.response?.data?.error;

    // A structured platform error — report its message verbatim.
    if (body) {
      return new V1Error(body.message || 'Request failed.', {
        status,
        code: body.code,
        unauthenticated: status === 401 || status === 403,
      });
    }

    // No response, or an unstructured 5xx: the platform backend itself is
    // not serving this request. (The Vite dev proxy answers 500 with an empty
    // body when the backend is down; a crashed backend answers 500 with
    // plain text. Both are infrastructure failures, not API rejections.)
    if (status == null || (status >= 500 && !error.response.data?.detail)) {
      return new V1Error(
        'The platform backend is not reachable. Start the backend (python3 backend/run.py) and reload.',
        { status: status || 0, offline: true }
      );
    }
    return new V1Error(error.message || 'Request failed.', { status });
  }
  return new V1Error(error?.message || 'Unexpected error.', { status: error?.status });
}

const client = axios.create({ baseURL: V1_BASE_URL, timeout: 20000 });

client.interceptors.response.use(
  (response) => response,
  (error) => {
    reportIfSignedOut(error);
    return Promise.reject(toV1Error(error));
  }
);

/** Run a request and return the data, with normalized errors. */
export async function request(method, url, body, config = {}) {
  const response = await client.request({ method, url, data: body, ...config });
  return response.data;
}

export { client };
export default client;
