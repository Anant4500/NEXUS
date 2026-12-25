import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react';
import * as authService from '@/services/authService';
import { onSignedOut } from '@/lib/session';

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null);
  const [initializing, setInitializing] = useState(true);
  // True after pressing "Sign out", so the next person to sign in starts at
  // the dashboard instead of the page the previous person was on.
  const [leftOnPurpose, setLeftOnPurpose] = useState(false);

  const refresh = useCallback(async () => {
    setUser(await authService.getSession());
  }, []);

  useEffect(() => {
    refresh().finally(() => setInitializing(false));
    // Expired, or ended by an administrator: any API call can discover it.
    return onSignedOut(() => setUser(null));
  }, [refresh]);

  const login = useCallback(async (email, password) => {
    const profile = await authService.login({ email, password });
    setLeftOnPurpose(false);
    setUser(profile);
    return profile;
  }, []);

  const logout = useCallback(async () => {
    try {
      await authService.logout();
    } finally {
      setLeftOnPurpose(true);
      setUser(null);
    }
  }, []);

  const value = useMemo(
    () => ({
      user,
      initializing,
      leftOnPurpose,
      login,
      logout,
      refresh,
      isAuthenticated: Boolean(user),
    }),
    [user, initializing, leftOnPurpose, login, logout, refresh]
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error('useAuth must be used within an AuthProvider');
  return ctx;
}
