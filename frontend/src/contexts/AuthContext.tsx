import React, { createContext, useContext, useEffect, useState } from 'react';
import { UserProfile } from '../types';
import { clearToken, dqApi, getToken, setToken } from '../lib/api';

interface AuthContextValue {
  user: UserProfile | null;
  isLoading: boolean;
  isAuthenticated: boolean;
  authError: string | null;
  login: (email: string, password: string) => Promise<void>;
  register: (payload: { email: string; password: string; full_name: string; role?: string }) => Promise<void>;
  startGuestSession: () => Promise<void>;
  logout: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | undefined>(undefined);

export const AuthProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [user, setUser] = useState<UserProfile | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [authError, setAuthError] = useState<string | null>(null);

  const startGuestSession = async () => {
    setAuthError(null);
    const res = await dqApi.guestSession();
    setToken(res.token);
    setUser(res.user);
  };

  useEffect(() => {
    async function restoreOrCreateGuest() {
      const token = getToken();
      if (token) {
        try {
          const res = await dqApi.me();
          setUser(res.user);
          setIsLoading(false);
          return;
        } catch {
          clearToken();
        }
      }
      try {
        await startGuestSession();
      } catch (err: any) {
        setAuthError(err?.message || 'Unable to connect to backend service.');
        setUser(null);
      } finally {
        setIsLoading(false);
      }
    }
    restoreOrCreateGuest();
  }, []);

  const login = async (email: string, password: string) => {
    const res = await dqApi.login(email, password);
    setToken(res.token);
    setUser(res.user);
    setAuthError(null);
  };

  const register = async (payload: { email: string; password: string; full_name: string; role?: string }) => {
    const res = await dqApi.register(payload);
    setToken(res.token);
    setUser(res.user);
    setAuthError(null);
  };

  const logout = async () => {
    clearToken();
    await startGuestSession();
  };

  return (
    <AuthContext.Provider
      value={{
        user,
        isLoading,
        isAuthenticated: Boolean(user),
        authError,
        login,
        register,
        startGuestSession,
        logout,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
};

export const useAuth = () => {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error('useAuth must be used inside AuthProvider');
  return ctx;
};
