import React, { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { ClipboardCheck, Download, RefreshCw, Search } from 'lucide-react';
import { api } from '../services/api';
import { StatusBadge } from '../components/StatusBadge';

export default function ComparisonHistoryPage() {
  const [records, setRecords] = useState([]);
  const [search, setSearch] = useState('');
  const [statusFilter, setStatusFilter] = useState('');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  const load = async () => {
    setLoading(true);
    setError('');
    try {
      const data = await api.listComparisons({ search, status: statusFilter });
      setRecords(data.comparisons || []);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
  }, [statusFilter]);

  return (
    <div className="stack">
      <div className="card">
        <div className="card-header">
          <div>
            <h3 className="card-title">Comparison History</h3>
            <p className="card-subtitle">All persisted verification runs stored in the backend database.</p>
          </div>
          <div className="row-actions">
            <div style={{ position: 'relative' }}>
              <Search size={14} style={{ position: 'absolute', left: 10, top: 10, color: '#64748b' }} />
              <input
                className="input"
                style={{ paddingLeft: 32, width: 220 }}
                placeholder="Search ID or filename..."
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                onKeyDown={(e) => e.key === 'Enter' && load()}
              />
            </div>
            <select
              className="select"
              style={{ width: 210 }}
              value={statusFilter}
              onChange={(e) => setStatusFilter(e.target.value)}
            >
              <option value="">All Verification Statuses</option>
              <option value="VERIFIED">VERIFIED</option>
              <option value="DISCREPANCIES FOUND">DISCREPANCIES FOUND</option>
              <option value="MANUAL REVIEW REQUIRED">MANUAL REVIEW REQUIRED</option>
            </select>
            <button type="button" className="btn btn-secondary btn-sm" onClick={load}>
              <RefreshCw size={14} /> Refresh
            </button>
          </div>
        </div>

        {error && <div className="banner banner-red" style={{ marginBottom: 14 }}>{error}</div>}

        <div className="table-wrap">
          <table className="table">
            <thead>
              <tr>
                <th>Comparison ID</th>
                <th>Document A / B</th>
                <th>Schema</th>
                <th>Match %</th>
                <th>Overall Status</th>
                <th>Review Status</th>
                <th>Created</th>
                <th>Actions</th>
              </tr>
            </thead>
            <tbody>
              {loading ? (
                <tr><td colSpan={8} className="empty-state">Loading history...</td></tr>
              ) : records.length === 0 ? (
                <tr><td colSpan={8} className="empty-state">No comparison records found.</td></tr>
              ) : (
                records.map((r) => (
                  <tr key={r.id}>
                    <td><code style={{ fontSize: 11.5 }}>{String(r.id).slice(0, 8)}...</code></td>
                    <td>
                      <strong>{r.doc_a_filename}</strong>
                      <span className="raw-subtext">vs {r.doc_b_filename}</span>
                    </td>
                    <td>
                      {r.schema_name}
                      <span className="raw-subtext">v{r.schema_version}</span>
                    </td>
                    <td>
                      <strong>
                        {r.match_percentage !== null && r.match_percentage !== undefined
                          ? `${Number(r.match_percentage).toFixed(2)}%`
                          : 'N/A'}
                      </strong>
                    </td>
                    <td><StatusBadge status={r.verification_status || r.status} /></td>
                    <td><StatusBadge status={r.review_status} /></td>
                    <td style={{ fontSize: 12, color: '#64748b' }}>
                      {r.created_at ? new Date(r.created_at).toLocaleString() : '—'}
                    </td>
                    <td>
                      <div className="row-actions">
                        <Link to={`/compare?id=${r.id}`} className="btn btn-secondary btn-sm">View</Link>
                        <Link to={`/review?id=${r.id}`} className="btn btn-secondary btn-sm" title="Manual Review">
                          <ClipboardCheck size={13} />
                        </Link>
                        <a href={api.getReportUrl(r.id, 'pdf')} className="btn btn-secondary btn-sm" title="Download PDF">
                          <Download size={13} />
                        </a>
                      </div>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
