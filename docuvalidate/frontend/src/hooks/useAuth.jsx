import React, { createContext, useContext, useEffect, useState } from 'react';
import { api } from '../services/api';

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [user, setUser] = useState(() => {
    try {
      return JSON.parse(localStorage.getItem('docuvalidate_user') || 'null');
    } catch {
      return null;
    }
  });
  const [loading, setLoading] = useState(!!localStorage.getItem('docuvalidate_token'));

  useEffect(() => {
    const token = localStorage.getItem('docuvalidate_token');
    if (token) {
      api.me()
        .then((u) => {
          setUser(u);
          localStorage.setItem('docuvalidate_user', JSON.stringify(u));
        })
        .catch(() => {
          localStorage.removeItem('docuvalidate_token');
          localStorage.removeItem('docuvalidate_user');
          setUser(null);
        })
        .finally(() => setLoading(false));
    }
    const onLogout = () => setUser(null);
    window.addEventListener('docuvalidate-logout', onLogout);
    return () => window.removeEventListener('docuvalidate-logout', onLogout);
  }, []);

  const login = async (username, password) => {
    const data = await api.login(username, password);
    localStorage.setItem('docuvalidate_token', data.token);
    localStorage.setItem('docuvalidate_user', JSON.stringify(data.user));
    setUser(data.user);
    return data.user;
  };

  const logout = async () => {
    try {
      await api.logout();
    } catch {
      // ignore
    }
    localStorage.removeItem('docuvalidate_token');
    localStorage.removeItem('docuvalidate_user');
    setUser(null);
  };

  return (
    <AuthContext.Provider value={{ user, loading, login, logout }}>
      {children}
    </AuthContext.Provider>
  );
}

export const useAuth = () => useContext(AuthContext);
