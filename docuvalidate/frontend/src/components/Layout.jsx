import React, { useEffect, useState } from 'react';
import { NavLink, useLocation } from 'react-router-dom';
import {
  BarChart3,
  ClipboardCheck,
  Cloud,
  Database,
  FileCheck2,
  Files,
  LayoutDashboard,
  LogOut,
  Menu,
  Settings,
  ShieldCheck,
  UploadCloud,
  X,
} from 'lucide-react';
import { api } from '../services/api';
import { useAuth } from '../hooks/useAuth';

const NAV = [
  { to: '/', label: 'Dashboard', icon: LayoutDashboard },
  { to: '/upload', label: 'Upload Documents', icon: UploadCloud },
  { to: '/documents', label: 'Document Records', icon: Files },
  { to: '/schemas', label: 'Schema Management', icon: Database },
  { to: '/validation', label: 'Validation Results', icon: FileCheck2 },
  { to: '/review', label: 'Manual Review', icon: ClipboardCheck },
  { to: '/audit', label: 'Audit History', icon: ShieldCheck },
  { to: '/analytics', label: 'Analytics', icon: BarChart3 },
  { to: '/cloud', label: 'Cloud Configuration', icon: Cloud },
  { to: '/settings', label: 'Settings', icon: Settings },
];

export default function Layout({ children }) {
  const { user, logout } = useAuth();
  const [open, setOpen] = useState(false);
  const [health, setHealth] = useState(null);
  const location = useLocation();

  useEffect(() => {
    api.getHealth().then(setHealth).catch(() => null);
  }, []);

  useEffect(() => setOpen(false), [location.pathname]);

  const current = NAV.find((n) => (n.to === '/' ? location.pathname === '/' : location.pathname.startsWith(n.to)));

  return (
    <div className="app-shell">
      <div className={`sidebar-overlay ${open ? 'open' : ''}`} onClick={() => setOpen(false)} />
      <aside className={`sidebar ${open ? 'open' : ''}`}>
        <div className="sidebar-brand">
          <div className="brand-icon"><FileCheck2 size={20} /></div>
          <div>
            <div className="brand-title">DocuValidate</div>
            <div className="brand-sub">Schema &amp; Normalization</div>
          </div>
          <button
            className="mobile-menu-btn"
            style={{ marginLeft: 'auto', color: '#fff', borderColor: 'rgba(255,255,255,0.2)' }}
            onClick={() => setOpen(false)}
          >
            <X size={16} />
          </button>
        </div>

        <nav className="sidebar-nav">
          {NAV.map(({ to, label, icon: Icon }) => (
            <NavLink key={to} to={to} end={to === '/'} className={({ isActive }) => `nav-link ${isActive ? 'active' : ''}`}>
              <Icon size={17} />
              <span>{label}</span>
            </NavLink>
          ))}
        </nav>

        <div className="sidebar-footer">
          <div style={{ color: '#fff', fontWeight: 700 }}>{user?.username}</div>
          <div style={{ marginTop: 2 }}>Role: <strong style={{ color: '#5eead4' }}>{user?.role}</strong></div>
          <button
            type="button"
            onClick={logout}
            className="btn btn-secondary btn-sm"
            style={{ width: '100%', marginTop: 10, background: 'rgba(255,255,255,0.08)', borderColor: 'rgba(255,255,255,0.14)', color: '#fff' }}
          >
            <LogOut size={13} /> Sign Out
          </button>
        </div>
      </aside>

      <div className="main-area">
        <header className="topbar">
          <div className="row-actions">
            <button className="mobile-menu-btn" onClick={() => setOpen(true)}><Menu size={18} /></button>
            <h1 className="topbar-title">{current?.label || 'DocuValidate'}</h1>
          </div>
          <div className="topbar-right">
            {health?.ocr?.available ? (
              <span className="badge badge-green">Tesseract {health.ocr.version} Ready</span>
            ) : health ? (
              <span className="badge badge-orange">OCR Unavailable</span>
            ) : null}
            <span className="badge badge-teal">Mode: {String(health?.storage_mode || 'local').toUpperCase()}</span>
            <span className="badge badge-blue">{user?.role}</span>
          </div>
        </header>
        <main className="content">{children}</main>
      </div>
    </div>
  );
}
