import React, { useEffect, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { CheckCircle2, RefreshCw, Save, XCircle } from 'lucide-react';
import { api } from '../services/api';
import { StatusBadge } from '../components/StatusBadge';

export default function ManualReviewPage() {
  const [searchParams, setSearchParams] = useSearchParams();
  const [queue, setQueue] = useState([]);
  const [selected, setSelected] = useState(null);
  const [editsA, setEditsA] = useState({});
  const [editsB, setEditsB] = useState({});
  const [reviewerId, setReviewerId] = useState('reviewer-01');
  const [reason, setReason] = useState('');
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');
  const [message, setMessage] = useState('');

  const hydrateEdits = (rec) => {
    const schemaFields = rec?.schema_snapshot?.fields || [];
    const a = {};
    const b = {};
    schemaFields.forEach((f) => {
      a[f.name] = rec?.doc_a_extracted_fields?.[f.name]?.raw_value ?? '';
      b[f.name] = rec?.doc_b_extracted_fields?.[f.name]?.raw_value ?? '';
    });
    setEditsA(a);
    setEditsB(b);
  };

  const loadQueue = async () => {
    const data = await api.listComparisons();
    const list = data.comparisons || [];
    setQueue(list);
    const targetId = searchParams.get('id') || list[0]?.id;
    if (targetId) {
      const full = await api.getComparison(targetId);
      setSelected(full);
      hydrateEdits(full);
    }
  };

  useEffect(() => {
    loadQueue().catch((err) => setError(err.message));
  }, []);

  const selectComparison = async (id) => {
    setError('');
    setMessage('');
    setSearchParams({ id });
    try {
      const full = await api.getComparison(id);
      setSelected(full);
      hydrateEdits(full);
    } catch (err) {
      setError(err.message);
    }
  };

  const buildCorrections = () => {
    const corrections = [];
    const schemaFields = selected?.schema_snapshot?.fields || [];
    schemaFields.forEach((f) => {
      const origA = selected?.doc_a_extracted_fields?.[f.name]?.raw_value ?? '';
      const origB = selected?.doc_b_extracted_fields?.[f.name]?.raw_value ?? '';
      if (String(editsA[f.name] ?? '') !== String(origA)) {
        corrections.push({ document: 'A', field_name: f.name, updated_value: editsA[f.name] });
      }
      if (String(editsB[f.name] ?? '') !== String(origB)) {
        corrections.push({ document: 'B', field_name: f.name, updated_value: editsB[f.name] });
      }
    });
    return corrections;
  };

  const submitAction = async (action) => {
    if (!selected) return;
    setError('');
    setMessage('');
    setSaving(true);
    try {
      const updated = await api.submitReview(selected.id, {
        action,
        reviewer_id: reviewerId,
        reason,
        corrections: buildCorrections(),
      });
      setSelected(updated);
      hydrateEdits(updated);
      setMessage(
        action === 'approve'
          ? 'Comparison approved and recorded in append-only audit log.'
          : action === 'reject'
          ? 'Comparison rejected and recorded in append-only audit log.'
          : 'Corrections saved, revalidated, and re-compared. Original OCR output preserved.'
      );
      const listData = await api.listComparisons();
      setQueue(listData.comparisons || []);
    } catch (err) {
      setError(err.message);
    } finally {
      setSaving(false);
    }
  };

  const schemaFields = selected?.schema_snapshot?.fields || [];

  return (
    <div className="stack">
      <div className="grid-2" style={{ gridTemplateColumns: '320px minmax(0, 1fr)' }}>
        <div className="card">
          <div className="card-header">
            <h3 className="card-title">Review Queue</h3>
            <span className="badge badge-slate">{queue.length}</span>
          </div>
          <div className="stack" style={{ gap: 8, maxHeight: 680, overflowY: 'auto' }}>
            {queue.length === 0 ? (
              <div className="empty-state">No comparisons available for review.</div>
            ) : (
              queue.map((item) => (
                <button
                  key={item.id}
                  type="button"
                  onClick={() => selectComparison(item.id)}
                  style={{
                    textAlign: 'left',
                    padding: 12,
                    borderRadius: 10,
                    cursor: 'pointer',
                    border: selected?.id === item.id ? '1.5px solid #2563eb' : '1px solid #e2e8f0',
                    background: selected?.id === item.id ? '#eff6ff' : '#fff',
                  }}
                >
                  <div style={{ fontWeight: 700, fontSize: 13 }}>{item.doc_a_filename}</div>
                  <div className="raw-subtext" style={{ marginBottom: 6 }}>vs {item.doc_b_filename}</div>
                  <div className="row-actions" style={{ gap: 6 }}>
                    <StatusBadge status={item.verification_status || item.status} />
                    <StatusBadge status={item.review_status} />
                  </div>
                </button>
              ))
            )}
          </div>
        </div>

        <div className="stack">
          {error && <div className="banner banner-red">{error}</div>}
          {message && <div className="banner banner-green">{message}</div>}

          {!selected ? (
            <div className="card empty-state">Select a comparison from the review queue.</div>
          ) : (
            <>
              <div className="card">
                <div className="card-header">
                  <div>
                    <h3 className="card-title">Review Comparison: {selected.schema_name} (v{selected.schema_version})</h3>
                    <p className="card-subtitle">
                      ID: <code>{selected.id}</code> · Match:{' '}
                      <strong>
                        {selected.match_percentage !== null && selected.match_percentage !== undefined
                          ? `${Number(selected.match_percentage).toFixed(2)}%`
                          : 'N/A'}
                      </strong>
                    </p>
                  </div>
                  <div className="row-actions">
                    <StatusBadge status={selected.verification_status} />
                    <StatusBadge status={selected.review_status} />
                  </div>
                </div>

                {/* Original Document Previews */}
                <div className="grid-2">
                  <div>
                    <div className="form-label" style={{ marginBottom: 6 }}>
                      Document A Preview ({selected.doc_a_filename})
                    </div>
                    {/\.(png|jpg|jpeg)$/i.test(selected.doc_a_filename) ? (
                      <img src={api.getDocumentPreviewUrl(selected.id, 'a')} alt="Doc A" className="preview-img" style={{ border: '1px solid #e2e8f0', borderRadius: 8 }} />
                    ) : /\.pdf$/i.test(selected.doc_a_filename) ? (
                      <iframe src={api.getDocumentPreviewUrl(selected.id, 'a')} title="Doc A" className="preview-frame" style={{ border: '1px solid #e2e8f0', borderRadius: 8, height: 220 }} />
                    ) : (
                      <pre className="mono-box" style={{ maxHeight: 220 }}>{selected.doc_a_extracted_text || '(Empty)'}</pre>
                    )}
                  </div>
                  <div>
                    <div className="form-label" style={{ marginBottom: 6 }}>
                      Document B Preview ({selected.doc_b_filename})
                    </div>
                    {/\.(png|jpg|jpeg)$/i.test(selected.doc_b_filename) ? (
                      <img src={api.getDocumentPreviewUrl(selected.id, 'b')} alt="Doc B" className="preview-img" style={{ border: '1px solid #e2e8f0', borderRadius: 8 }} />
                    ) : /\.pdf$/i.test(selected.doc_b_filename) ? (
                      <iframe src={api.getDocumentPreviewUrl(selected.id, 'b')} title="Doc B" className="preview-frame" style={{ border: '1px solid #e2e8f0', borderRadius: 8, height: 220 }} />
                    ) : (
                      <pre className="mono-box" style={{ maxHeight: 220 }}>{selected.doc_b_extracted_text || '(Empty)'}</pre>
                    )}
                  </div>
                </div>
              </div>

              {/* Editable Extracted Values */}
              <div className="card">
                <div className="card-header">
                  <div>
                    <h3 className="card-title">Correct Extracted Values</h3>
                    <p className="card-subtitle">
                      Original OCR outputs are preserved separately. Corrections are logged with reviewer ID and timestamp.
                    </p>
                  </div>
                </div>
                <div className="table-wrap">
                  <table className="table">
                    <thead>
                      <tr>
                        <th>Field</th>
                        <th>Document A (Original → Override)</th>
                        <th>Document B (Original → Override)</th>
                      </tr>
                    </thead>
                    <tbody>
                      {schemaFields.map((f) => {
                        const origA = selected?.doc_a_original_extracted_fields?.[f.name]?.raw_value;
                        const origB = selected?.doc_b_original_extracted_fields?.[f.name]?.raw_value;
                        return (
                          <tr key={f.name}>
                            <td>
                              <strong>{f.label}</strong>
                              <span className="raw-subtext">{f.type}{f.required ? ' · required' : ''}</span>
                            </td>
                            <td>
                              <input
                                className="input"
                                value={editsA[f.name] ?? ''}
                                placeholder="Missing"
                                onChange={(e) => setEditsA((prev) => ({ ...prev, [f.name]: e.target.value }))}
                              />
                              <span className="raw-subtext">Original OCR: {origA ?? 'Missing'}</span>
                            </td>
                            <td>
                              <input
                                className="input"
                                value={editsB[f.name] ?? ''}
                                placeholder="Missing"
                                onChange={(e) => setEditsB((prev) => ({ ...prev, [f.name]: e.target.value }))}
                              />
                              <span className="raw-subtext">Original OCR: {origB ?? 'Missing'}</span>
                            </td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>

                <div className="grid-2" style={{ marginTop: 16 }}>
                  <div className="form-group">
                    <label className="form-label">Reviewer ID</label>
                    <input className="input" value={reviewerId} onChange={(e) => setReviewerId(e.target.value)} />
                  </div>
                  <div className="form-group">
                    <label className="form-label">Review Reason / Notes (required for Approve / Reject)</label>
                    <input className="input" value={reason} onChange={(e) => setReason(e.target.value)} placeholder="Explain correction, approval, or rejection decision..." />
                  </div>
                </div>

                <div className="row-actions" style={{ marginTop: 16 }}>
                  <button type="button" className="btn btn-primary" disabled={saving} onClick={() => submitAction('revalidate')}>
                    <RefreshCw size={14} /> Save Corrections, Revalidate &amp; Re-compare
                  </button>
                  <button type="button" className="btn btn-success" disabled={saving} onClick={() => submitAction('approve')}>
                    <CheckCircle2 size={14} /> Approve Comparison
                  </button>
                  <button type="button" className="btn btn-danger" disabled={saving} onClick={() => submitAction('reject')}>
                    <XCircle size={14} /> Reject Comparison
                  </button>
                </div>
              </div>

              {/* Correction History */}
              {(selected.manual_corrections || []).length > 0 && (
                <div className="card">
                  <h3 className="card-title" style={{ marginBottom: 10 }}>
                    <Save size={15} /> Correction History ({selected.manual_corrections.length})
                  </h3>
                  <div className="table-wrap">
                    <table className="table">
                      <thead>
                        <tr>
                          <th>Document</th>
                          <th>Field</th>
                          <th>Previous</th>
                          <th>Updated</th>
                          <th>Reviewer</th>
                          <th>Timestamp</th>
                        </tr>
                      </thead>
                      <tbody>
                        {selected.manual_corrections.map((c, i) => (
                          <tr key={i}>
                            <td>Doc {c.document}</td>
                            <td><strong>{c.field_name}</strong></td>
                            <td>{c.previous_value ?? <em>Missing</em>}</td>
                            <td><strong>{c.updated_value ?? <em>Missing</em>}</strong></td>
                            <td>{c.reviewer_id}</td>
                            <td style={{ fontSize: 12, color: '#64748b' }}>
                              {c.timestamp ? new Date(c.timestamp).toLocaleString() : '—'}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </div>
              )}
            </>
          )}
        </div>
      </div>
    </div>
  );
}
