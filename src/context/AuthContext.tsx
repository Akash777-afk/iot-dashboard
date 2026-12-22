import { createContext, useContext } from 'react';
import type { AuthUser } from '../api/client';

export interface AuthContextValue {
  authenticated: boolean;
  user: AuthUser | null;
  logout: () => void;
}

export const AuthContext = createContext<AuthContextValue | null>(null);

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error('useAuth must be used within AuthContext.Provider');
  }
  return ctx;
}
