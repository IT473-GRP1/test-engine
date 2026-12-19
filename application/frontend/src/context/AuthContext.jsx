import { createContext, useCallback, useContext, useMemo, useState } from 'react';
import { api } from '../api/index.js';

const AuthContext = createContext(null);
const STORAGE_KEY = 'foodfast.auth.v1';

export function AuthProvider({ children }) {
  const [session, setSession] = useState(() => {
    try {
      return JSON.parse(sessionStorage.getItem(STORAGE_KEY));
    } catch {
      return null;
    }
  });

  const login = useCallback(async (username, password) => {
    const result = await api.login(username, password);
    sessionStorage.setItem(STORAGE_KEY, JSON.stringify(result));
    setSession(result);
    return result.user;
  }, []);

  const logout = useCallback(() => {
    sessionStorage.removeItem(STORAGE_KEY);
    setSession(null);
  }, []);

  const value = useMemo(
    () => ({ user: session?.user ?? null, token: session?.token ?? null, login, logout }),
    [session, login, logout],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error('useAuth must be used inside <AuthProvider>');
  return ctx;
}
