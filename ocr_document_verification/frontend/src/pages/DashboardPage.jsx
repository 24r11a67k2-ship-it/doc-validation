import React, { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  AlertTriangle,
  ArrowRight,
  FileSearch,
  RefreshCw,
} from 'lucide-react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { api } from '../services/api';
import { StatusBadge } from '../components/StatusBadge';

const STATUS_COLORS = {
  VERIFIED: '#16a34a',
  'DISCREPANCIES FOUND': '#dc2626',
  'MANUAL REVIEW REQUIRED': '#ea580c',
  PENDING: '#64748b',
};

export default function DashboardPage() {
  const [analytics, setAnalytics] = useState(null);
  const [recent, setRecent] = useState([]);
  const [health, setHealth] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  const loadData = async () => {
    setLoading(true);
    setError('');
    try {
      const [a, c, h] = await Promise.all([
        api.getAnalytics(),
        api.listComparisons(),
        api.getHealth(),
      ]);
      setAnalytics(a);
      setRecent((c.comparisons || []).slice(0, 6));
      setHealth(h);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadData();
  }, []);

  return (
    <div className="stack">
      <div className="card" style={{ background: 'linear-gradient(120deg, #0b162c 0%, #1e3a8a 100%)', color: '#fff', border: 'none' }}>
        <div className="row-actions" style={{ justifyContent: 'space-between' }}>
          <div>
            <h2 style={{ margin: 0, fontSize: 22, fontWeight: 800 }}>
              OCR Document Verification &amp; Comparison System
            </h2>
            <p style={{ margin: '6px 0 0', color: '#cbd5e1', fontSize: 14 }}>
              Upload Document A (Reference) and Document B (Verification) to run local extraction, normalization, schema validation, and field-by-field comparison.
            </p>
          </div>
          <div className="row-actions">
            <Link to="/compare" className="btn btn-primary" style={{ background: '#3b82f6' }}>
              <FileSearch size={16} /> New Comparison
            </Link>
            <button type="button" className="btn btn-secondary btn-sm" onClick={loadData}>
              <RefreshCw size={14} /> Refresh
            </button>
          </div>
        </div>
      </div>

      {health && !health.ocr?.available && (
        <div className="banner banner-orange">
          <AlertTriangle size={18} style={{ flexShrink: 0, marginTop: 2 }} />
          <div>
            <strong>Tesseract OCR is not installed on this machine.</strong>{' '}
            {health.ocr?.message} See <code>README.md</code> for Windows installation instructions.
          </div>
        </div>
      )}

      {error && <div className="banner banner-red">{error}</div>}

      <div className="grid-4">
        <div className="kpi-card">
          <span className="kpi-label">Total Comparisons</span>
          <span className="kpi-value blue">{loading ? '—' : analytics?.total_comparisons ?? 0}</span>
          <span className="kpi-hint">Stored in {health?.storage_backend || 'sqlite'}</span>
        </div>
        <div className="kpi-card">
          <span className="kpi-label">Verified</span>
          <span className="kpi-value green">{loading ? '—' : analytics?.verified_count ?? 0}</span>
          <span className="kpi-hint">100% match &amp; valid</span>
        </div>
        <div className="kpi-card">
          <span className="kpi-label">Discrepancies</span>
          <span className="kpi-value red">{loading ? '—' : analytics?.discrepancies_count ?? 0}</span>
          <span className="kpi-hint">Differing field values</span>
        </div>
        <div className="kpi-card">
          <span className="kpi-label">Manual Review Required</span>
          <span className="kpi-value orange">{loading ? '—' : analytics?.manual_review_count ?? 0}</span>
          <span className="kpi-hint">
            Avg Match:{' '}
            {analytics?.average_match_percentage !== null && analytics?.average_match_percentage !== undefined
              ? `${analytics.average_match_percentage}%`
              : 'N/A'}
          </span>
        </div>
      </div>

      <div className="grid-2">
        <div className="card">
          <div className="card-header">
            <h3 className="card-title">Verification Status Distribution</h3>
          </div>
          {(analytics?.status_distribution || []).length === 0 ? (
            <div className="empty-state">No comparisons yet. Run your first comparison to populate charts.</div>
          ) : (
            <div style={{ width: '100%', height: 260 }}>
              <ResponsiveContainer>
                <PieChart>
                  <Pie
                    data={analytics.status_distribution}
                    dataKey="count"
                    nameKey="status"
                    cx="50%"
                    cy="50%"
                    innerRadius={56}
                    outerRadius={92}
                    paddingAngle={3}
                  >
                    {analytics.status_distribution.map((entry, idx) => (
                      <Cell key={idx} fill={STATUS_COLORS[entry.status] || '#2563eb'} />
                    ))}
                  </Pie>
                  <Tooltip />
                </PieChart>
              </ResponsiveContainer>
            </div>
          )}
        </div>

        <div className="card">
          <div className="card-header">
            <h3 className="card-title">Average Match % by Document Schema</h3>
          </div>
          {(analytics?.by_schema || []).length === 0 ? (
            <div className="empty-state">Schema statistics will appear after comparing documents.</div>
          ) : (
            <div style={{ width: '100%', height: 260 }}>
              <ResponsiveContainer>
                <BarChart data={analytics.by_schema}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                  <XAxis dataKey="schema" tick={{ fontSize: 12 }} />
                  <YAxis domain={[0, 100]} unit="%" tick={{ fontSize: 12 }} />
                  <Tooltip />
                  <Bar dataKey="avg_match_percentage" fill="#2563eb" radius={[6, 6, 0, 0]} name="Avg Match %" />
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
        </div>
      </div>

      <div className="card">
        <div className="card-header">
          <h3 className="card-title">Recent Comparisons</h3>
          <Link to="/history" className="btn btn-secondary btn-sm">
            View All <ArrowRight size={14} />
          </Link>
        </div>
        {recent.length === 0 ? (
          <div className="empty-state">
            No comparisons found yet. Go to <Link to="/compare">Document Comparison</Link> and click{' '}
            <strong>Load Sample Documents</strong> or upload your own files.
          </div>
        ) : (
          <div className="table-wrap">
            <table className="table">
              <thead>
                <tr>
                  <th>Documents</th>
                  <th>Schema</th>
                  <th>Match %</th>
                  <th>Verification Status</th>
                  <th>Review</th>
                  <th>Action</th>
                </tr>
              </thead>
              <tbody>
                {recent.map((item) => (
                  <tr key={item.id}>
                    <td>
                      <div style={{ fontWeight: 600 }}>{item.doc_a_filename}</div>
                      <div className="raw-subtext">vs {item.doc_b_filename}</div>
                    </td>
                    <td>{item.schema_name} <span className="raw-subtext">v{item.schema_version}</span></td>
                    <td>
                      <strong>
                        {item.match_percentage !== null && item.match_percentage !== undefined
                          ? `${Number(item.match_percentage).toFixed(2)}%`
                          : 'N/A'}
                      </strong>
                    </td>
                    <td><StatusBadge status={item.verification_status || item.status} /></td>
                    <td><StatusBadge status={item.review_status} /></td>
                    <td>
                      <Link to={`/compare?id=${item.id}`} className="btn btn-secondary btn-sm">
                        Open Report
                      </Link>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}
