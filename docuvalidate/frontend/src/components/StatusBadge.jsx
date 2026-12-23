import React from 'react';
import { AlertTriangle, CheckCircle2, Clock, Loader2, XCircle } from 'lucide-react';

export function StatusBadge({ status }) {
  const s = String(status || 'UPLOADED').toUpperCase();
  if (s === 'VALID' || s === 'VALIDATED' || s === 'TP' || s === 'TN') {
    return <span className="badge badge-green"><CheckCircle2 size={11} /> {s}</span>;
  }
  if (s === 'INVALID' || s === 'REJECTED' || s === 'PROCESSING_FAILED' || s === 'ERROR' || s === 'FP' || s === 'FN') {
    return <span className="badge badge-red"><XCircle size={11} /> {s.replaceAll('_', ' ')}</span>;
  }
  if (s === 'NEEDS_REVIEW' || s === 'MISSING' || s === 'REVIEW' || s === 'WARNING' || s === 'OPTIONAL_MISSING') {
    return <span className="badge badge-orange"><AlertTriangle size={11} /> {s.replaceAll('_', ' ')}</span>;
  }
  if (s === 'PROCESSING') {
    return <span className="badge badge-blue"><Loader2 size={11} className="spin" /> {s}</span>;
  }
  return <span className="badge badge-slate"><Clock size={11} /> {s.replaceAll('_', ' ')}</span>;
}
