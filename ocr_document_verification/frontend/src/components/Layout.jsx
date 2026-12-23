import React, { useEffect, useState } from 'react';
import { NavLink, useLocation } from 'react-router-dom';
import {
  BarChart3,
  ClipboardCheck,
  Database,
  FileSearch,
  History,
  LayoutDashboard,
  Menu,
  ScanText,
  ShieldCheck,
  X,
} from 'lucide-react';
import { api } from '../services/api';

const NAV_ITEMS = [
  { to: '/', label: 'Dashboard', icon: LayoutDashboard },
  { to: '/compare', label: 'Document Comparison', icon: FileSearch },
  { to: '/history', label: 'Comparison History', icon: History },
  { to: '/schemas', label: 'Schema Management', icon: Database },
  { to: '/review', label: 'Manual Review', icon: ClipboardCheck },
  { to: '/analytics', label: 'Analytics', icon: BarChart3 },
  { to: '/audit', label: 'Audit History', icon: ShieldCheck },
];

export default function Layout({ children }) {
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [health, setHealth] = useState(null);
  const location = useLocation();

  useEffect(() => {
    api.getHealth().then(setHealth).catch(() => setHealth({ offline: true }));
  }, []);

  useEffect(() => {
    setSidebarOpen(false);
  }, [location.pathname]);

  const currentNav = NAV_ITEMS.find((item) =>
    item.to === '/' ? location.pathname === '/' : location.pathname.startsWith(item.to)
  );

  return (
    <div className="app-shell">
      <div
        className={`sidebar-overlay ${sidebarOpen ? 'open' : ''}`}
        onClick={() => setSidebarOpen(false)}
      />
      <aside className={`sidebar ${sidebarOpen ? 'open' : ''}`}>
        <div className="sidebar-brand">
          <div className="brand-icon">
            <ScanText size={21} />
          </div>
          <div>
            <div className="brand-title">DocVerify OCR</div>
            <div className="brand-subtitle">Verification &amp; Comparison</div>
          </div>
          <button
            className="mobile-menu-btn"
            style={{ marginLeft: 'auto', color: '#fff', borderColor: 'rgba(255,255,255,0.2)' }}
            onClick={() => setSidebarOpen(false)}
            aria-label="Close navigation"
          >
            <X size={16} />
          </button>
        </div>

        <nav className="sidebar-nav">
          {NAV_ITEMS.map(({ to, label, icon: Icon }) => (
            <NavLink
              key={to}
              to={to}
              end={to === '/'}
              className={({ isActive }) => `nav-link ${isActive ? 'active' : ''}`}
            >
              <Icon size={18} />
              <span>{label}</span>
            </NavLink>
          ))}
        </nav>

        <div className="sidebar-footer">
          <div style={{ fontWeight: 600, color: '#e2e8f0', marginBottom: 4 }}>
            Local-First OCR Engine
          </div>
          <div>
            Storage: <strong style={{ color: '#93c5fd' }}>{health?.storage_backend || 'sqlite'}</strong>
          </div>
        </div>
      </aside>

      <div className="main-area">
        <header className="topbar">
          <div className="topbar-left">
            <button
              className="mobile-menu-btn"
              onClick={() => setSidebarOpen(true)}
              aria-label="Open navigation"
            >
              <Menu size={18} />
            </button>
            <h1 className="topbar-title">
              {currentNav ? currentNav.label : 'OCR Document Verification'}
            </h1>
          </div>
          <div className="topbar-right">
            {health?.offline ? (
              <span className="badge badge-red">Backend Offline</span>
            ) : health?.ocr?.available ? (
              <span className="badge badge-green" title={health.ocr.cmd}>
                Tesseract {health.ocr.version} Ready
              </span>
            ) : health ? (
              <span className="badge badge-orange" title={health.ocr?.message}>
                Tesseract Not Detected
              </span>
            ) : null}
            {health && !health.offline && (
              <span className="badge badge-blue">
                DB: {String(health.storage_backend || 'sqlite').toUpperCase()}
              </span>
            )}
          </div>
        </header>

        <main className="content">{children}</main>
      </div>
    </div>
  );
}
