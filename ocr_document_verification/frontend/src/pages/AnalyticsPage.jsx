import React, { useEffect, useState } from 'react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  Line,
  LineChart,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { api } from '../services/api';

const PIE_COLORS = ['#16a34a', '#dc2626', '#ea580c', '#2563eb', '#64748b'];

export default function AnalyticsPage() {
  const [data, setData] = useState(null);
  const [error, setError] = useState('');

  useEffect(() => {
    api.getAnalytics().then(setData).catch((err) => setError(err.message));
  }, []);

  if (error) return <div className="banner banner-red">{error}</div>;
  if (!data) return <div className="card empty-state">Loading analytics...</div>;

  return (
    <div className="stack">
      <div className="grid-4">
        <div className="kpi-card">
          <span className="kpi-label">Total Comparisons</span>
          <span className="kpi-value blue">{data.total_comparisons}</span>
        </div>
        <div className="kpi-card">
          <span className="kpi-label">Verified Rate</span>
          <span className="kpi-value green">
            {data.total_comparisons ? `${Math.round((data.verified_count / data.total_comparisons) * 100)}%` : 'N/A'}
          </span>
        </div>
        <div className="kpi-card">
          <span className="kpi-label">Average Match %</span>
          <span className="kpi-value blue">
            {data.average_match_percentage !== null && data.average_match_percentage !== undefined
              ? `${data.average_match_percentage}%`
              : 'N/A'}
          </span>
        </div>
        <div className="kpi-card">
          <span className="kpi-label">Needs Attention</span>
          <span className="kpi-value orange">{data.discrepancies_count + data.manual_review_count}</span>
        </div>
      </div>

      <div className="grid-2">
        <div className="card">
          <h3 className="card-title" style={{ marginBottom: 12 }}>Daily Verification Trend</h3>
          {(data.daily_trend || []).length === 0 ? (
            <div className="empty-state">No trend data yet.</div>
          ) : (
            <div style={{ width: '100%', height: 270 }}>
              <ResponsiveContainer>
                <LineChart data={data.daily_trend}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                  <XAxis dataKey="date" tick={{ fontSize: 11.5 }} />
                  <YAxis allowDecimals={false} />
                  <Tooltip />
                  <Legend />
                  <Line type="monotone" dataKey="verified" stroke="#16a34a" strokeWidth={2} name="Verified" />
                  <Line type="monotone" dataKey="discrepancies" stroke="#dc2626" strokeWidth={2} name="Discrepancies" />
                  <Line type="monotone" dataKey="review_required" stroke="#ea580c" strokeWidth={2} name="Manual Review" />
                </LineChart>
              </ResponsiveContainer>
            </div>
          )}
        </div>

        <div className="card">
          <h3 className="card-title" style={{ marginBottom: 12 }}>Status Breakdown</h3>
          {(data.status_distribution || []).length === 0 ? (
            <div className="empty-state">No status data yet.</div>
          ) : (
            <div style={{ width: '100%', height: 270 }}>
              <ResponsiveContainer>
                <PieChart>
                  <Pie data={data.status_distribution} dataKey="count" nameKey="status" cx="50%" cy="50%" outerRadius={92} label>
                    {data.status_distribution.map((_, idx) => (
                      <Cell key={idx} fill={PIE_COLORS[idx % PIE_COLORS.length]} />
                    ))}
                  </Pie>
                  <Tooltip />
                  <Legend />
                </PieChart>
              </ResponsiveContainer>
            </div>
          )}
        </div>
      </div>

      <div className="grid-2">
        <div className="card">
          <h3 className="card-title" style={{ marginBottom: 12 }}>Top Mismatched / Missing / Invalid Fields</h3>
          {(data.top_problem_fields || []).length === 0 ? (
            <div className="empty-state">No problematic fields recorded yet.</div>
          ) : (
            <div style={{ width: '100%', height: 270 }}>
              <ResponsiveContainer>
                <BarChart data={data.top_problem_fields} layout="vertical" margin={{ left: 20 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                  <XAxis type="number" allowDecimals={false} />
                  <YAxis type="category" dataKey="field" width={120} tick={{ fontSize: 12 }} />
                  <Tooltip />
                  <Bar dataKey="count" fill="#ea580c" radius={[0, 6, 6, 0]} name="Occurrences" />
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
        </div>

        <div className="card">
          <h3 className="card-title" style={{ marginBottom: 12 }}>Validation Error Types</h3>
          {(data.validation_error_types || []).length === 0 ? (
            <div className="empty-state">No schema validation errors recorded yet.</div>
          ) : (
            <div style={{ width: '100%', height: 270 }}>
              <ResponsiveContainer>
                <BarChart data={data.validation_error_types}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                  <XAxis dataKey="error_type" tick={{ fontSize: 11 }} />
                  <YAxis allowDecimals={false} />
                  <Tooltip />
                  <Bar dataKey="count" fill="#dc2626" radius={[6, 6, 0, 0]} name="Count" />
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
