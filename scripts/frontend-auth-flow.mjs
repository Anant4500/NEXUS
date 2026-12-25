/**
 * Frontend auth-flow regression test for Supabase Auth architecture.
 *
 * Verifies that:
 * 1. Supabase client is properly initialized and configured for browser auth.
 * 2. authService interfaces with Supabase Auth (no mock/offline fallback).
 * 3. Invalid credentials reject with clean, friendly errors.
 * 4. getSession and getAccessToken return null when signed out.
 * 5. Platform client (/api/v1) enforces Bearer authorization and handles 401s.
 * 6. Live FastAPI backend enforces JWT authentication on /api/v1/auth/me.
 * 7. Live signup flow registers user and passes metadata cleanly.
 * 8. Server auto-provisions NEXUS profile with immutable role ANALYST (metadata escalation rejected).
 * 9. Live login acquires session and resolves NEXUS profile from /api/v1/auth/me.
 * 10. RBAC: ANALYST is prohibited from investigator mutations (POST /api/v1/cases returns 403).
 * 11. Direct Supabase PostgREST table access is rejected (table privileges revoked).
 * 12. Logout purges session and subsequent API requests fail with 401.
 *
 * Run: npm run test:frontend-auth
 */
import { createServer } from 'vite';

const BACKEND_URL = process.env.VITE_CNA_TARGET || 'http://127.0.0.1:8001/api/v1';

const SERVER = await createServer({
  server: { middlewareMode: true },
  appType: 'custom',
  logLevel: 'error',
});
const load = (p) => SERVER.ssrLoadModule(p);

const { client, V1Error } = await load('/src/services/v1/client.js');
client.defaults.baseURL = BACKEND_URL;
const authService = await load('/src/services/authService.js');
const { supabase } = await load('/src/lib/supabase.js');

let failures = 0;
function check(label, ok, detail = '') {
  console.log(`  ${ok ? 'ok  ' : 'FAIL'} ${label}${detail ? ` — ${detail}` : ''}`);
  if (!ok) failures += 1;
}

console.log('NEXUS Frontend Auth Architecture Verification\n');

// 1. Supabase Client Configuration
check('Supabase client is configured', authService.isSupabaseReady() === true);
check('No session when signed out', (await authService.getSession()) === null);
check('No access token when signed out', (await authService.getAccessToken()) === null);

// 2. Auth state change listener registration
const unsub = authService.onAuthChange(({ event }) => {});
check('onAuthChange returns unsubscribe function', typeof unsub === 'function');
if (typeof unsub === 'function') unsub();

// 3. Invalid credentials rejected cleanly without mock fallback
let loginError = null;
try {
  await authService.login({
    email: 'nonexistent.analyst@nexus.internal',
    password: 'definitely-invalid-password-12345',
  });
} catch (e) {
  loginError = e;
}
check(
  'Invalid credentials rejected cleanly',
  loginError !== null && /invalid email or password|no account with that email/i.test(loginError.message),
  loginError?.message
);

// 4. Client handles unauthenticated requests
let unauthError = null;
try {
  await client.get('/auth/me');
} catch (e) {
  unauthError = e;
}
check(
  'client.get(/auth/me) without token returns 401 V1Error',
  unauthError instanceof V1Error && unauthError.status === 401,
  `status=${unauthError?.status}, code=${unauthError?.code}`
);

// 5. Client with malformed token rejected
let malformedError = null;
try {
  await client.get('/auth/me', {
    headers: { Authorization: 'Bearer malformed.bogus.jwt' },
  });
} catch (e) {
  malformedError = e;
}
check(
  'client.get(/auth/me) with invalid token returns 401',
  malformedError instanceof V1Error && malformedError.status === 401,
  `status=${malformedError?.status}`
);

// 6. Backend health verification
let healthOk = false;
try {
  const healthRes = await client.get('/health');
  healthOk = healthRes.data?.status === 'ok' && healthRes.data?.database?.connected === true;
} catch {
  healthOk = false;
}
check('FastAPI backend health check (/health)', healthOk);

// 7. Live End-to-End User Flow (Signup -> Auto-provision -> Login -> RBAC -> Logout)
const rand = Math.random().toString(36).slice(2, 9);
const testEmail = `analyst.flow.${Date.now()}.${rand}@nexus.internal`;
const testPassword = `Pass_${Date.now()}!${rand}`;
const testName = `Test Analyst ${rand}`;

let signUpUser = null;
try {
  const { data: signUpData, error: sErr } = await supabase.auth.signUp({
    email: testEmail,
    password: testPassword,
    options: {
      data: {
        full_name: testName,
        role: 'ADMIN', // Deliberate role escalation test
      },
    },
  });
  if (sErr) throw sErr;
  signUpUser = signUpData.user;
} catch (e) {
  console.error('Sign-up failed:', e.message);
}
check('Live test account registered in Supabase Auth', Boolean(signUpUser?.id), `id=${signUpUser?.id}`);

// 8. Sign in with the registered test account
let loginProfile = null;
try {
  loginProfile = await authService.login({
    email: testEmail,
    password: testPassword,
  });
} catch (e) {
  console.error('Login failed:', e.message);
}
check(
  'Live test user signs in and fetches profile via authService.login()',
  Boolean(loginProfile && loginProfile.email === testEmail),
  `email=${loginProfile?.email}`
);

// 9. Verify server auto-provisioning role is ANALYST (metadata escalation rejected)
check(
  'Server auto-provisions NEXUS profile with role ANALYST (metadata escalation rejected)',
  loginProfile?.role === 'ANALYST',
  `role=${loginProfile?.role}`
);

// 10. Direct authenticated call to GET /api/v1/auth/me returns 200
let meProfile = null;
try {
  const meRes = await client.get('/auth/me');
  meProfile = meRes.data || meRes;
} catch (e) {
  console.error('GET /auth/me failed:', e.message);
}
check(
  'GET /api/v1/auth/me returns 200 with correct profile',
  meProfile?.email === testEmail && meProfile?.role === 'ANALYST',
  `id=${meProfile?.id}, role=${meProfile?.role}`
);

// 11. RBAC: ANALYST is prohibited from creating cases (POST /api/v1/cases returns 403)
let rbacBlocked = false;
let rbacStatus = 0;
try {
  await client.post('/cases', {
    case_number: `CASE-FAIL-${rand}`,
    title: 'Unauthorized Case Attempt',
  });
} catch (err) {
  rbacStatus = err.status;
  rbacBlocked = err.status === 403;
}
check(
  'RBAC enforcement: ANALYST attempting POST /cases returns 403',
  rbacBlocked,
  `status=${rbacStatus}`
);

// 12. Direct Supabase PostgREST table access is blocked (table privileges revoked)
let directTableBlocked = false;
try {
  const { status: directStatus } = await supabase.from('case').select('*');
  directTableBlocked = directStatus === 401 || directStatus === 403;
} catch {
  directTableBlocked = true;
}
check('Direct Supabase Data API access to application tables is blocked', directTableBlocked);

// 13. Logout executes cleanly and clears session
let logoutOk = false;
try {
  await authService.logout();
  logoutOk = true;
} catch {
  logoutOk = false;
}
check('authService.logout() executes cleanly', logoutOk);
check('Session cleared after logout', (await authService.getSession()) === null);

// 14. GET /api/v1/auth/me after logout returns 401
let postLogoutUnauth = false;
try {
  await client.get('/auth/me');
} catch (err) {
  postLogoutUnauth = err.status === 401;
}
check('GET /api/v1/auth/me after logout returns 401', postLogoutUnauth);

await SERVER.close();

if (failures) {
  console.error(`\n${failures} check(s) failed.`);
  process.exit(1);
}
console.log('\nAll frontend auth architecture checks passed.');
