import React, { createContext, useContext, useEffect, useState } from 'react';
import { CompanyUser, getCurrentUser, loginCompany, signupCompany } from '../services/api';

interface AuthContextType {
  user: CompanyUser | null;
  token: string | null;
  loading: boolean;
  login: (email: string, password: string) => Promise<void>;
  signup: (payload: {
    company_name: string;
    email: string;
    password: string;
    websites: Array<{
      name: string;
      metrics_url: string;
      environment: string;
      memory_limit_mb: number;
    }>;
  }) => Promise<any>;
  logout: () => void;
}

const AuthContext = createContext<AuthContextType | undefined>(undefined);

const TOKEN_KEY = 'autoheal_auth_token';

export const AuthProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [user, setUser] = useState<CompanyUser | null>(null);
  const [token, setToken] = useState<string | null>(() => localStorage.getItem(TOKEN_KEY));
  const [loading, setLoading] = useState<boolean>(true);

  useEffect(() => {
    let mounted = true;
    const stored = localStorage.getItem(TOKEN_KEY);
    if (!stored) {
      setLoading(false);
      return;
    }
    getCurrentUser(stored)
      .then((u) => {
        if (mounted) {
          setUser(u);
          setToken(stored);
          setLoading(false);
        }
      })
      .catch(() => {
        if (mounted) {
          localStorage.removeItem(TOKEN_KEY);
          setUser(null);
          setToken(null);
          setLoading(false);
        }
      });
    return () => {
      mounted = false;
    };
  }, []);

  const login = async (email: string, password: string) => {
    const res = await loginCompany({ email, password });
    localStorage.setItem(TOKEN_KEY, res.token);
    setToken(res.token);
    setUser(res.user);
  };

  const signup = async (payload: {
    company_name: string;
    email: string;
    password: string;
    websites: Array<{
      name: string;
      metrics_url: string;
      environment: string;
      memory_limit_mb: number;
    }>;
  }) => {
    const res = await signupCompany(payload);
    localStorage.setItem(TOKEN_KEY, res.token);
    setToken(res.token);
    setUser(res.user);
    return res;
  };

  const logout = () => {
    localStorage.removeItem(TOKEN_KEY);
    setToken(null);
    setUser(null);
  };

  return (
    <AuthContext.Provider value={{ user, token, loading, login, signup, logout }}>
      {children}
    </AuthContext.Provider>
  );
};

export const useAuth = () => {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error('useAuth must be used within AuthProvider');
  return ctx;
};
