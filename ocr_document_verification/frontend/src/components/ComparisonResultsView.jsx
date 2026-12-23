import React, { useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  AlertTriangle,
  CheckCircle2,
  ClipboardCheck,
  Copy,
  Download,
  FileJson,
  FileSpreadsheet,
  FileText,
  RotateCcw,
  Search,
  ShieldAlert,
  XCircle,
} from 'lucide-react';
import { api } from '../services/api';
import { StatusBadge } from './StatusBadge';
import {
  downloadVerifiedCsv,
  downloadVerifiedDocx,
  downloadVerifiedPdf,
  downloadVerifiedTxt,
} from '../utils/exportVerifiedDoc';

const STATUS_FILTERS = [
  'ALL',
  'MATCH',
  'MISMATCH',
  'MISSING_IN_A',
  'MISSING_IN_B',
  'MISSING_IN_BOTH',
  'INVALID',
  'REVIEW_REQUIRED',
];

export default function ComparisonResultsView({ record, onStartNew }) {
  const [search, setSearch] = useState('');
  const [statusFilter, setStatusFilter] = useState('ALL');
  const [copied, setCopied] = useState(false);

  const comp = record?.comparison_result || {};
  const summary = comp.summary || {};
  const rows = comp.rows || [];
  const valA = record?.doc_a_validation || {};
  const valB = record?.doc_b_validation || {};
  const validationErrors = [...(valA.errors || []), ...(valB.errors || [])];

  const filteredRows = useMemo(() => {
    return rows.filter((row) => {
      if (statusFilter !== 'ALL' && row.status !== statusFilter) return false;
      if (search.trim()) {
        const q = search.toLowerCase();
        const hay = `${row.label || ''} ${row.field_name || ''} ${row.document_a_raw || ''} ${row.document_b_raw || ''} ${row.document_a_display || ''} ${row.document_b_display || ''} ${row.status || ''}`.toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });
  }, [rows, search, statusFilter]);

  const handleCopy = async () => {
    const payload = {
      comparison_id: record.id,
      overall_status: record.verification_status,
      match_percentage: record.match_percentage,
      schema: `${record.schema_name} (v${record.schema_version})`,
      rows: rows.map((r) => ({
        field: r.label,
        doc_a: r.document_a_display,
        doc_b: r.document_b_display,
        status: r.status,
      })),
    };
    await navigator.clipboard.writeText(JSON.stringify(payload, null, 2));
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  const overall = record?.verification_status || summary.overall_status || 'PENDING';
  const bannerClass =
    overall === 'VERIFIED'
      ? 'banner-green'
      : overall === 'DISCREPANCIES FOUND'
      ? 'banner-red'
      : 'banner-orange';

  const BannerIcon =
    overall === 'VERIFIED'
      ? CheckCircle2
      : overall === 'DISCREPANCIES FOUND'
      ? XCircle
      : AlertTriangle;

  const matchDisplay =
    record?.match_percentage !== null && record?.match_percentage !== undefined
      ? `${Number(record.match_percentage).toFixed(2)}%`
      : 'N/A';

  const lowConfA = record?.doc_a_extraction_meta?.low_confidence_words || [];
  const lowConfB = record?.doc_b_extraction_meta?.low_confidence_words || [];

  return (
    <div className="stack">
      {/* Overall Status Banner */}
      <div className={`banner ${bannerClass}`} style={{ justifyContent: 'space-between', flexWrap: 'wrap' }}>
        <div style={{ display: 'flex', gap: 12, alignItems: 'flex-start' }}>
          <BannerIcon size={24} style={{ marginTop: 2, flexShrink: 0 }} />
          <div>
            <div style={{ fontWeight: 800, fontSize: 16 }}>
              Overall Verification Result: {overall}
            </div>
            <div style={{ fontSize: 13.5, marginTop: 4 }}>
              {(summary.overall_reasons || []).join(' ') || 'Comparison completed.'}
            </div>
            <div style={{ fontSize: 12, marginTop: 6, opacity: 0.85 }}>
              Comparison ID: <strong>{record.id}</strong> · Schema: <strong>{record.schema_name} (v{record.schema_version})</strong>
              {record.review_status && record.review_status !== 'PENDING' && (
                <> · Review Decision: <strong>{record.review_status}</strong></>
              )}
            </div>
          </div>
        </div>
        <div className="row-actions">
          <Link to={`/review?id=${record.id}`} className="btn btn-secondary btn-sm">
            <ClipboardCheck size={14} /> Open Manual Review
          </Link>
        </div>
      </div>

      {/* KPI Summary Cards */}
      <div className="grid-6">
        <div className="kpi-card">
          <span className="kpi-label">Total Checked</span>
          <span className="kpi-value">{summary.total_fields_checked ?? 0}</span>
          <span className="kpi-hint">of {summary.total_schema_fields ?? 0} schema fields</span>
        </div>
        <div className="kpi-card">
          <span className="kpi-label">Matched</span>
          <span className="kpi-value green">{summary.matched_fields ?? 0}</span>
          <span className="kpi-hint">Exact post-normalization</span>
        </div>
        <div className="kpi-card">
          <span className="kpi-label">Mismatched</span>
          <span className="kpi-value red">{summary.mismatched_fields ?? 0}</span>
          <span className="kpi-hint">Conflicting values</span>
        </div>
        <div className="kpi-card">
          <span className="kpi-label">Missing</span>
          <span className="kpi-value orange">{summary.missing_fields ?? 0}</span>
          <span className="kpi-hint">A:{summary.missing_in_a ?? 0} B:{summary.missing_in_b ?? 0} Both:{summary.missing_in_both ?? 0}</span>
        </div>
        <div className="kpi-card">
          <span className="kpi-label">Invalid / Review</span>
          <span className="kpi-value orange">
            {(summary.invalid_fields ?? 0) + (summary.review_required_fields ?? 0)}
          </span>
          <span className="kpi-hint">Invalid: {summary.invalid_fields ?? 0} · Review: {summary.review_required_fields ?? 0}</span>
        </div>
        <div className="kpi-card">
          <span className="kpi-label">Match Percentage</span>
          <span className={`kpi-value ${record.match_percentage === 100 ? 'green' : record.match_percentage >= 70 ? 'blue' : 'red'}`}>
            {matchDisplay}
          </span>
          <span className="kpi-hint">Matched ÷ Applicable</span>
        </div>
      </div>

      {/* Action Buttons */}
      <div className="card" style={{ padding: '14px 18px' }}>
        <div className="row-actions" style={{ justifyContent: 'space-between', flexWrap: 'wrap', gap: 10 }}>
          <div className="row-actions" style={{ flexWrap: 'wrap', gap: 8 }}>
            <a className="btn btn-primary btn-sm" href={api.getReportUrl(record.id, 'pdf')}>
              <FileText size={14} /> Download PDF Report
            </a>
            <a className="btn btn-secondary btn-sm" href={api.getReportUrl(record.id, 'csv')}>
              <FileSpreadsheet size={14} /> Download CSV
            </a>
            <a className="btn btn-secondary btn-sm" href={api.getReportUrl(record.id, 'json')}>
              <FileJson size={14} /> Download JSON
            </a>
            <button type="button" className="btn btn-secondary btn-sm" onClick={handleCopy}>
              <Copy size={14} /> {copied ? 'Copied!' : 'Copy Results'}
            </button>
          </div>
          {onStartNew && (
            <button type="button" className="btn btn-secondary btn-sm" onClick={onStartNew}>
              <RotateCcw size={14} /> Start New Comparison
            </button>
          )}
        </div>

        {/* Download Auto-Corrected Verification Document */}
        <div className="row-actions" style={{ marginTop: 12, paddingTop: 12, borderTop: '1px solid #e2e8f0', flexWrap: 'wrap', gap: 8 }}>
          <span style={{ fontSize: 12.5, fontWeight: 600, color: '#334155', marginRight: 4 }}>
            Verified Document:
          </span>
          <button type="button" className="btn btn-primary btn-sm" onClick={() => downloadVerifiedDocx(record)}>
            <Download size={14} /> Word (.docx)
          </button>
          <button type="button" className="btn btn-secondary btn-sm" onClick={() => downloadVerifiedCsv(record)}>
            <FileSpreadsheet size={14} /> CSV (.csv)
          </button>
          <button type="button" className="btn btn-secondary btn-sm" onClick={() => downloadVerifiedTxt(record)}>
            <FileText size={14} /> TXT (.txt)
          </button>
          <button type="button" className="btn btn-secondary btn-sm" onClick={() => downloadVerifiedPdf(record)}>
            <FileText size={14} /> PDF (.pdf)
          </button>
        </div>
      </div>

      {/* OCR Confidence Card */}
      <div className="grid-2">
        {[
          { side: 'A', label: 'Document A (Reference)', name: record.doc_a_filename, used: record.doc_a_ocr_used, conf: record.doc_a_ocr_confidence, low: lowConfA, meta: record.doc_a_extraction_meta },
          { side: 'B', label: 'Document B (Verification)', name: record.doc_b_filename, used: record.doc_b_ocr_used, conf: record.doc_b_ocr_confidence, low: lowConfB, meta: record.doc_b_extraction_meta },
        ].map((doc) => (
          <div className="card" key={doc.side}>
            <div className="card-header" style={{ marginBottom: 8 }}>
              <div>
                <h4 className="card-title">{doc.label}</h4>
                <div className="card-subtitle">{doc.name}</div>
              </div>
              <span className={`badge ${doc.used ? 'badge-blue' : 'badge-slate'}`}>
                {doc.used ? 'Tesseract OCR Used' : 'Digital Text Extraction'}
              </span>
            </div>
            <div style={{ fontSize: 13.5, color: '#334155' }}>
              OCR Confidence:{' '}
              <strong>{doc.conf !== null && doc.conf !== undefined ? `${doc.conf}%` : 'N/A (Digital / Direct text)'}</strong>
            </div>
            {doc.low.length > 0 && (
              <div className="banner banner-orange" style={{ marginTop: 10, padding: '8px 12px', fontSize: 12.5 }}>
                <AlertTriangle size={15} style={{ flexShrink: 0, marginTop: 1 }} />
                <div>
                  <strong>{doc.low.length} low-confidence OCR token(s):</strong>{' '}
                  {doc.low.slice(0, 8).map((w) => `${w.text} (${w.confidence}%)`).join(', ')}
                </div>
              </div>
            )}
            <div style={{ fontSize: 11.5, color: '#64748b', marginTop: 8 }}>
              Note: OCR confidence indicates text recognition clarity only and does not prove document authenticity.
            </div>
          </div>
        ))}
      </div>

      {/* Comparison Table */}
      <div className="card">
        <div className="card-header">
          <div>
            <h3 className="card-title">Field-by-Field Comparison</h3>
            <p className="card-subtitle">
              Exact matching on identifiers, dates, and numeric amounts; configurable fuzzy review on names/text (threshold: {summary.fuzzy_threshold ?? record.fuzzy_threshold}%).
            </p>
          </div>
          <div className="row-actions">
            <div style={{ position: 'relative' }}>
              <Search size={14} style={{ position: 'absolute', left: 10, top: 10, color: '#64748b' }} />
              <input
                className="input"
                style={{ paddingLeft: 32, width: 220 }}
                placeholder="Search fields or values..."
                value={search}
                onChange={(e) => setSearch(e.target.value)}
              />
            </div>
            <select
              className="select"
              style={{ width: 185 }}
              value={statusFilter}
              onChange={(e) => setStatusFilter(e.target.value)}
            >
              {STATUS_FILTERS.map((s) => (
                <option key={s} value={s}>
                  {s === 'ALL' ? 'All Statuses' : s.replaceAll('_', ' ')}
                </option>
              ))}
            </select>
          </div>
        </div>

        <div className="table-wrap">
          <table className="table">
            <thead>
              <tr>
                <th>Field</th>
                <th>Document A (Reference)</th>
                <th>Document B (Verification)</th>
                <th>Status</th>
                <th>Notes / Similarity</th>
              </tr>
            </thead>
            <tbody>
              {filteredRows.length === 0 ? (
                <tr>
                  <td colSpan={5} style={{ textAlign: 'center', color: '#64748b', padding: 28 }}>
                    No fields match your filter.
                  </td>
                </tr>
              ) : (
                filteredRows.map((row) => {
                  const isMismatch = row.status === 'MISMATCH' || row.status === 'INVALID';
                  const isReview = row.status === 'REVIEW_REQUIRED' || row.status.startsWith('MISSING_');
                  return (
                    <tr
                      key={row.field_name}
                      className={isMismatch ? 'row-mismatch' : isReview ? 'row-review' : ''}
                    >
                      <td>
                        <strong>{row.label}</strong>
                        <span className="raw-subtext">
                          {row.field_name}{row.required ? ' · required' : ''}
                        </span>
                      </td>
                      <td>
                        <span className={isMismatch ? 'diff-value' : ''}>
                          {row.document_a_display}
                        </span>
                        {row.document_a_raw && row.document_a_raw !== row.document_a_display && (
                          <span className="raw-subtext">
                            Raw ({row.document_a_source_label || 'text'}): "{row.document_a_raw}"
                          </span>
                        )}
                      </td>
                      <td>
                        <span className={isMismatch ? 'diff-value' : ''}>
                          {row.document_b_display}
                        </span>
                        {row.document_b_raw && row.document_b_raw !== row.document_b_display && (
                          <span className="raw-subtext">
                            Raw ({row.document_b_source_label || 'text'}): "{row.document_b_raw}"
                          </span>
                        )}
                      </td>
                      <td>
                        <StatusBadge status={row.status} />
                      </td>
                      <td style={{ fontSize: 12.5, color: '#475569' }}>
                        {row.note}
                        {row.similarity_score !== null && row.similarity_score !== undefined && (
                          <span className="raw-subtext">
                            Fuzzy similarity: <strong>{row.similarity_score}%</strong>
                          </span>
                        )}
                      </td>
                    </tr>
                  );
                })
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* Validation Errors */}
      {validationErrors.length > 0 && (
        <div className="card">
          <div className="card-header">
            <h3 className="card-title">
              <ShieldAlert size={17} color="#b91c1c" /> Schema Validation Issues ({validationErrors.length})
            </h3>
            <span className="badge badge-red">No silent auto-corrections applied</span>
          </div>
          <div className="table-wrap">
            <table className="table">
              <thead>
                <tr>
                  <th>Document</th>
                  <th>Field</th>
                  <th>Original Value</th>
                  <th>Error Type</th>
                  <th>Severity</th>
                  <th>Description</th>
                  <th>Expected Format</th>
                </tr>
              </thead>
              <tbody>
                {validationErrors.map((err, idx) => (
                  <tr key={idx}>
                    <td><span className="badge badge-slate">Doc {err.document}</span></td>
                    <td><strong>{err.field_name}</strong></td>
                    <td>{err.original_value ?? <em>Missing</em>}</td>
                    <td><code style={{ fontSize: 12 }}>{err.error_type}</code></td>
                    <td>
                      <span className={`badge ${err.severity === 'error' ? 'badge-red' : 'badge-orange'}`}>
                        {err.severity.toUpperCase()}
                      </span>
                    </td>
                    <td>{err.error_description}</td>
                    <td style={{ fontSize: 12.5, color: '#475569' }}>{err.expected_format}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* Side-by-side Extracted Text */}
      <div className="grid-2">
        <div className="card">
          <div className="card-header">
            <h3 className="card-title">Extracted Text — Document A</h3>
            <span className="badge badge-slate">{record.doc_a_filename}</span>
          </div>
          <pre className="mono-box">{record.doc_a_extracted_text || '(No text extracted)'}</pre>
        </div>
        <div className="card">
          <div className="card-header">
            <h3 className="card-title">Extracted Text — Document B</h3>
            <span className="badge badge-slate">{record.doc_b_filename}</span>
          </div>
          <pre className="mono-box">{record.doc_b_extracted_text || '(No text extracted)'}</pre>
        </div>
      </div>
    </div>
  );
}