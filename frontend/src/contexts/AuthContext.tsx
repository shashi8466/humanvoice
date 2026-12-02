import React, { createContext, useContext, useState, useEffect } from 'react';
import { User, AuthResponse } from '../types';
import { api, setAdminSession } from '../services/api';

interface AuthContextType {
  user: User | null;
  isAdmin: boolean;
  loading: boolean;
  login: (email: string, pass: string) => Promise<void>;
  register: (email: string, pass: string, name?: string) => Promise<void>;
  logout: () => void;
  refreshUser: () => Promise<void>;
}

const AuthContext = createContext<AuthContextType | undefined>(undefined);

export const AuthProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(true);

  const isAdmin = !!user?.is_admin;
  setAdminSession(isAdmin, !!user);

  const refreshUser = async () => {
    try {
      const token = localStorage.getItem('voiceverse_token');
      if (token) {
        const u = await api.getMe();
        setUser(u);
      } else {
        setUser(null);
      }
    } catch {
      localStorage.removeItem('voiceverse_token');
      setUser(null);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    refreshUser();
    const onUnauthorized = () => setUser(null);
    window.addEventListener('voiceverse:unauthorized', onUnauthorized);
    return () => window.removeEventListener('voiceverse:unauthorized', onUnauthorized);
  }, []);

  const login = async (email: string, pass: string) => {
    const res: AuthResponse = await api.login(email, pass);
    localStorage.setItem('voiceverse_token', res.access_token);
    setUser(res.user);
  };

  const register = async (email: string, pass: string, name?: string) => {
    const res: AuthResponse = await api.register(email, pass, name);
    localStorage.setItem('voiceverse_token', res.access_token);
    setUser(res.user);
  };

  const logout = () => {
    localStorage.removeItem('voiceverse_token');
    setUser(null);
  };

  return (
    <AuthContext.Provider value={{ user, isAdmin, loading, login, register, logout, refreshUser }}>
      {children}
    </AuthContext.Provider>
  );
};

export const useAuth = () => {
  const context = useContext(AuthContext);
  if (!context) {
    throw new Error('useAuth must be used within an AuthProvider');
  }
  return context;
};

