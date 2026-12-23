import React, { useEffect, useState } from 'react';
import { RefreshCw, ShieldCheck } from 'lucide-react';
import { api } from '../services/api';

const EVENT_TYPES = [
  '',
  'DOCUMENTS_UPLOADED',
  'OCR_EXTRACTION_COMPLETED',
  'OCR_FAILED',
  'VALIDATION_COMPLETED',
  'COMPARISON_COMPLETED',
  'MANUAL_CORRECTION',
  'REVIEW_APPROVED',
  'REVIEW_REJECTED',
];

export default function AuditHistoryPage() {
  const [events, setEvents] = useState([]);
  const [eventType, setEventType] = useState('');
  const [comparisonId, setComparisonId] = useState('');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  const load = async () => {
    setLoading(true);
    setError('');
    try {
      const data = await api.getGlobalAudit({ event_type: eventType, comparison_id: comparisonId });
      setEvents(data.events || []);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
  }, [eventType]);

  return (
    <div className="stack">
      <div className="banner banner-blue">
        <ShieldCheck size={18} style={{ flexShrink: 0, marginTop: 2 }} />
        <div>
          <strong>Append-Only Immutable Audit Trail:</strong> Every upload, OCR extraction, validation, comparison, manual correction, approval, and rejection is logged permanently. Audit update and delete endpoints are disabled, and DynamoDB uses conditional writes to prevent overwrites.
        </div>
      </div>

      <div className="card">
        <div className="card-header">
          <div>
            <h3 className="card-title">Audit Events ({events.length})</h3>
            <p className="card-subtitle">Filter by event type or comparison ID.</p>
          </div>
          <div className="row-actions">
            <input
              className="input"
              style={{ width: 230 }}
              placeholder="Comparison ID (exact)"
              value={comparisonId}
              onChange={(e) => setComparisonId(e.target.value)}
              onKeyDown={(e) => e.key === 'Enter' && load()}
            />
            <select className="select" style={{ width: 230 }} value={eventType} onChange={(e) => setEventType(e.target.value)}>
              {EVENT_TYPES.map((t) => (
                <option key={t} value={t}>{t || 'All Event Types'}</option>
              ))}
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
                <th>Timestamp</th>
                <th>Event Type</th>
                <th>Actor</th>
                <th>Comparison ID</th>
                <th>Summary</th>
              </tr>
            </thead>
            <tbody>
              {loading ? (
                <tr><td colSpan={5} className="empty-state">Loading audit history...</td></tr>
              ) : events.length === 0 ? (
                <tr><td colSpan={5} className="empty-state">No audit events recorded yet.</td></tr>
              ) : (
                events.map((e) => (
                  <tr key={e.event_id}>
                    <td style={{ fontSize: 12, color: '#64748b', whiteSpace: 'nowrap' }}>
                      {e.timestamp ? new Date(e.timestamp).toLocaleString() : '—'}
                    </td>
                    <td><span className="badge badge-blue">{e.event_type}</span></td>
                    <td style={{ fontWeight: 600 }}>{e.actor}</td>
                    <td><code style={{ fontSize: 11.5 }}>{String(e.comparison_id).slice(0, 8)}...</code></td>
                    <td style={{ fontSize: 13 }}>{e.summary}</td>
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
