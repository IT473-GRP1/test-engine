import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react';
import { api, setToken, setUnauthorizedHandler } from '../lib/api.js';

const AuthContext = createContext(null);
const STORAGE_KEY = 'foodfast.auth.v2';

// Where each role lands after signing in.
export const HOME_BY_ROLE = { customer: '/', driver: '/driver', dispatcher: '/dispatch', admin: '/admin/products' };

function load() {
  try {
    const saved = JSON.parse(localStorage.getItem(STORAGE_KEY));
    if (saved?.token && saved?.user) {
      setToken(saved.token);
      return saved;
    }
  } catch {
    /* ignore */
  }
  return null;
}

export function AuthProvider({ children }) {
  const [session, setSession] = useState(load);
  const [expired, setExpired] = useState(false);

  const save = useCallback((next) => {
    setToken(next?.token ?? null);
    if (next) localStorage.setItem(STORAGE_KEY, JSON.stringify(next));
    else localStorage.removeItem(STORAGE_KEY);
    setSession(next);
  }, []);

  const logout = useCallback(() => save(null), [save]);

  // A 401 on any request means the token expired or was revoked: sign out.
  useEffect(() => {
    setUnauthorizedHandler(() => {
      save(null);
      setExpired(true);
    });
  }, [save]);

  // Refresh the stored profile once per load (name or role may have changed).
  useEffect(() => {
    if (!session?.token) return;
    api.me().then((user) => save({ token: session.token, user })).catch(() => {});
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const login = useCallback(
    async (username, password) => {
      const result = await api.login(username, password);
      save(result);
      setExpired(false);
      return result.user;
    },
    [save],
  );

  const signup = useCallback(
    async (body) => {
      const result = await api.signup(body);
      save(result);
      setExpired(false);
      return result.user;
    },
    [save],
  );

  const updateUser = useCallback((user) => setSession((s) => {
    const next = { ...s, user: { ...s.user, ...user } };
    localStorage.setItem(STORAGE_KEY, JSON.stringify(next));
    return next;
  }), []);

  const replaceToken = useCallback((token) => setSession((s) => {
    const next = { ...s, token };
    setToken(token);
    localStorage.setItem(STORAGE_KEY, JSON.stringify(next));
    return next;
  }), []);

  const value = useMemo(
    () => ({
      user: session?.user ?? null,
      token: session?.token ?? null,
      expired,
      dismissExpired: () => setExpired(false),
      login,
      signup,
      logout,
      updateUser,
      replaceToken,
    }),
    [session, expired, login, signup, logout, updateUser, replaceToken],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error('useAuth must be used inside <AuthProvider>');
  return ctx;
}
