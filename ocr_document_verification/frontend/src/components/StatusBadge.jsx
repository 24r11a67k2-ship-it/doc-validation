import React from 'react';
import {
  AlertTriangle,
  CheckCircle2,
  Clock,
  HelpCircle,
  XCircle,
} from 'lucide-react';

export function StatusBadge({ status }) {
  const s = String(status || 'PENDING').toUpperCase();
  if (s === 'MATCH' || s === 'VERIFIED' || s === 'APPROVED') {
    return (
      <span className="badge badge-green">
        <CheckCircle2 size={12} /> {s}
      </span>
    );
  }
  if (s === 'MISMATCH' || s === 'INVALID' || s === 'DISCREPANCIES FOUND' || s === 'REJECTED') {
    return (
      <span className="badge badge-red">
        <XCircle size={12} /> {s}
      </span>
    );
  }
  if (
    s === 'MISSING_IN_A' ||
    s === 'MISSING_IN_B' ||
    s === 'MISSING_IN_BOTH' ||
    s === 'REVIEW_REQUIRED' ||
    s === 'MANUAL REVIEW REQUIRED'
  ) {
    return (
      <span className="badge badge-orange">
        <AlertTriangle size={12} /> {s.replaceAll('_', ' ')}
      </span>
    );
  }
  if (s === 'UPLOADED' || s === 'EXTRACTED' || s === 'VALIDATED' || s === 'COMPARED') {
    return (
      <span className="badge badge-blue">
        <Clock size={12} /> {s}
      </span>
    );
  }
  return (
    <span className="badge badge-slate">
      <HelpCircle size={12} /> {s}
    </span>
  );
}
