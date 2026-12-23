import React, { useState } from 'react';
import { FileCheck2, Lock } from 'lucide-react';
import { useAuth } from '../hooks/useAuth';

export default function LoginPage() {
  const { login } = useAuth();
  const [username, setUsername] = useState('admin');
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');
  const [submitting, setSubmitting] = useState(false);

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError('');
    setSubmitting(true);
    try {
      await login(username, password);
    } catch (err) {
      setError(err.message);
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="login-shell">
      <div className="login-card">
        <div style={{ display: 'flex', alignItems: 'center', gap: 12, marginBottom: 18 }}>
          <div className="brand-icon"><FileCheck2 size={22} /></div>
          <div>
            <h1 style={{ margin: 0, fontSize: 22, fontWeight: 800 }}>DocuValidate</h1>
            <div style={{ fontSize: 12.5, color: '#64748b' }}>Automated Document Schema Validation</div>
          </div>
        </div>

        <form onSubmit={handleSubmit} className="stack" style={{ gap: 14 }}>
          {error && <div className="banner banner-red">{error}</div>}
          <div className="form-group">
            <label className="form-label">Username</label>
            <input className="input" required value={username} onChange={(e) => setUsername(e.target.value)} />
          </div>
          <div className="form-group">
            <label className="form-label">Password</label>
            <input className="input" type="password" required value={password} onChange={(e) => setPassword(e.target.value)} placeholder="Enter password" />
          </div>
          <button type="submit" className="btn btn-primary" disabled={submitting} style={{ padding: '11px' }}>
            <Lock size={15} /> {submitting ? 'Signing in...' : 'Sign In'}
          </button>
        </form>

        <div style={{ marginTop: 18, padding: 12, background: '#f8fafc', borderRadius: 10, border: '1px solid #e2e8f0', fontSize: 12, color: '#475569' }}>
          <strong>Local Demo Accounts (Synthetic Environment):</strong>
          <div style={{ marginTop: 4 }}>Admin: <code>admin</code> / <code>admin123</code></div>
          <div>Operator: <code>operator</code> / <code>operator123</code></div>
          <div>Reviewer: <code>reviewer</code> / <code>reviewer123</code></div>
        </div>
      </div>
    </div>
  );
}
