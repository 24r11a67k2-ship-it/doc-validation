const API_BASE = (import.meta.env.VITE_API_BASE_URL || '').replace(/\/$/, '');

async function request(path, options = {}) {
  const res = await fetch(`${API_BASE}${path}`, options);
  const contentType = res.headers.get('content-type') || '';
  const data = contentType.includes('application/json') ? await res.json() : await res.text();
  if (!res.ok) {
    const message = (data && data.error) || (typeof data === 'string' && data) || `Request failed (${res.status})`;
    const err = new Error(message);
    err.status = res.status;
    err.data = data;
    throw err;
  }
  return data;
}

export const api = {
  getHealth: () => request('/api/health/'),

  // Schemas
  getSchemas: () => request('/api/schemas/'),
  createSchema: (payload) =>
    request('/api/schemas/', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),

  // Samples
  getSamples: () => request('/api/samples/'),
  loadSample: (sampleId, fuzzyThreshold = 85) =>
    request('/api/samples/load/', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ sample_id: sampleId, fuzzy_threshold: fuzzyThreshold }),
    }),

  // Comparisons pipeline
  uploadComparison: (docA, docB, schemaSlug, fuzzyThreshold = 85) => {
    const form = new FormData();
    form.append('document_a', docA);
    form.append('document_b', docB);
    form.append('schema_slug', schemaSlug);
    form.append('fuzzy_threshold', String(fuzzyThreshold));
    return request('/api/comparisons/upload/', {
      method: 'POST',
      body: form,
    });
  },
  extractComparison: (id) => request(`/api/comparisons/${id}/extract/`, { method: 'POST' }),
  validateComparison: (id) => request(`/api/comparisons/${id}/validate/`, { method: 'POST' }),
  compareComparison: (id, fuzzyThreshold) =>
    request(`/api/comparisons/${id}/compare/`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(fuzzyThreshold !== undefined ? { fuzzy_threshold: fuzzyThreshold } : {}),
    }),

  // Reads
  listComparisons: (params = {}) => {
    const qs = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v) qs.set(k, v);
    });
    const suffix = qs.toString() ? `?${qs.toString()}` : '';
    return request(`/api/comparisons/${suffix}`);
  },
  getComparison: (id) => request(`/api/comparisons/${id}/`),
  getComparisonResults: (id) => request(`/api/comparisons/${id}/results/`),

  // Review
  submitReview: (id, payload) =>
    request(`/api/comparisons/${id}/review/`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),

  // Audit
  getComparisonAudit: (id) => request(`/api/comparisons/${id}/audit/`),
  getGlobalAudit: (params = {}) => {
    const qs = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v) qs.set(k, v);
    });
    const suffix = qs.toString() ? `?${qs.toString()}` : '';
    return request(`/api/audit/${suffix}`);
  },

  // Analytics
  getAnalytics: () => request('/api/analytics/'),

  // Direct URLs
  getReportUrl: (id, format = 'pdf') => `${API_BASE}/api/comparisons/${id}/report/?format=${format}`,
  getDocumentPreviewUrl: (id, side) => `${API_BASE}/api/comparisons/${id}/document/${side}/`,
};
