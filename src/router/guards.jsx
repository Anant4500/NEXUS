import { Navigate, useLocation } from 'react-router-dom';
import { useAuth } from '@/context/AuthContext';
import { PageLoader } from '@/components/ui/LoadingState';
import { ChangePasswordPage } from '@/pages/ChangePasswordPage';

/** Blocks access for unauthenticated visitors. */
export function ProtectedRoute({ children }) {
  const { user, isAuthenticated, initializing, leftOnPurpose } = useAuth();
  const location = useLocation();

  if (initializing) return <PageLoader label="Restoring session…" />;
  if (!isAuthenticated) {
    const state = leftOnPurpose ? undefined : { from: location.pathname + location.search };
    return <Navigate to="/login" replace state={state} />;
  }
  // Signed in with a password an administrator issued: choose your own first.
  if (user.must_change_password) return <ChangePasswordPage />;
  return children;
}

/** The home page and the sign-in pages. Whoever is signed in goes on to the workspace. */
export function PublicOnlyRoute({ children }) {
  const { isAuthenticated, initializing } = useAuth();
  const location = useLocation();

  if (initializing) return <PageLoader label="Restoring session…" />;
  if (isAuthenticated) return <Navigate to={location.state?.from || '/dashboard'} replace />;
  return children;
}

/**
 * Hides a page from roles that cannot use it. The backend enforces the same
 * rule; this only avoids showing someone a page of errors.
 */
export function RoleRoute({ roles, children }) {
  const { user } = useAuth();
  if (!roles.includes(user?.role)) return <Navigate to="/dashboard" replace />;
  return children;
}
