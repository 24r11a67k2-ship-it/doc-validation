import axios from 'axios';

const BASE = (import.meta.env.VITE_API_BASE_URL || '').replace(/\/$/, '');

const client = axios.create({
  baseURL: BASE,
});

client.interceptors.request.use((config) => {
  const token = localStorage.getItem('docuvalidate_token');
  if (token) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

client.interceptors.response.use(
  (res) => res,
  (err) => {
    if (err.response?.status === 401 && !err.config?.url?.includes('/auth/login/')) {
      localStorage.removeItem('docuvalidate_token');
      localStorage.removeItem('docuvalidate_user');
      window.dispatchEvent(new Event('docuvalidate-logout'));
    }
    const msg = err.response?.data?.error || err.message || 'Request failed';
    const e = new Error(msg);
    e.status = err.response?.status;
    e.data = err.response?.data;
    return Promise.reject(e);
  }
);

export const api = {
  getHealth: () => client.get('/api/health/').then((r) => r.data),
  getCloudConfig: () => client.get('/api/cloud-config/').then((r) => r.data),

  // Auth
  login: (username, password) => client.post('/api/auth/login/', { username, password }).then((r) => r.data),
  logout: () => client.post('/api/auth/logout/').then((r) => r.data),
  me: () => client.get('/api/auth/me/').then((r) => r.data),

  // Dashboard & Analytics
  getDashboard: () => client.get('/api/dashboard/').then((r) => r.data),
  getAnalytics: () => client.get('/api/analytics/').then((r) => r.data),
  runEvaluation: (fileOrPayload) => {
    if (fileOrPayload instanceof File) {
      const fd = new FormData();
      fd.append('file', fileOrPayload);
      return client.post('/api/evaluation/run/', fd).then((r) => r.data);
    }
    return client.post('/api/evaluation/run/', fileOrPayload || {}).then((r) => r.data);
  },

  // Documents
  uploadDocuments: (files, category, schemaId, onUploadProgress) => {
    const fd = new FormData();
    files.forEach((f) => fd.append('files', f));
    fd.append('document_category', category);
    fd.append('schema_id', schemaId);
    fd.append('auto_process', 'true');
    return client.post('/api/documents/upload/', fd, { onUploadProgress }).then((r) => r.data);
  },
  listDocuments: (params = {}) => client.get('/api/documents/', { params }).then((r) => r.data),
  getDocument: (id) => client.get(`/api/documents/${id}/`).then((r) => r.data),
  getDocumentValidation: (id) => client.get(`/api/documents/${id}/validation/`).then((r) => r.data),
  processDocument: (id) => client.post(`/api/documents/${id}/process/`).then((r) => r.data),
  getDocumentAudit: (id) => client.get(`/api/documents/${id}/audit/`).then((r) => r.data),
  getDocumentFileBlob: (id) => client.get(`/api/documents/${id}/file/`, { responseType: 'blob' }).then((r) => r.data),
  downloadReport: async (id, format = 'pdf') => {
    const res = await client.get(`/api/documents/${id}/report/`, {
      params: { format },
      responseType: 'blob',
    });
    const url = URL.createObjectURL(res.data);
    const a = document.createElement('a');
    a.href = url;
    a.download = `docuvalidate_${String(id).slice(0, 8)}.${format}`;
    a.click();
    URL.revokeObjectURL(url);
  },

  // Review
  getReviewQueue: () => client.get('/api/review-queue/').then((r) => r.data),
  reviewDocument: (id, payload) => client.post(`/api/documents/${id}/review/`, payload).then((r) => r.data),

  // Audit
  getGlobalAudit: (params = {}) => client.get('/api/audit/', { params }).then((r) => r.data),

  // Schemas
  getSchemas: () => client.get('/api/schemas/').then((r) => r.data),
  getSchema: (id) => client.get(`/api/schemas/${id}/`).then((r) => r.data),
  createSchema: (payload) => client.post('/api/schemas/', payload).then((r) => r.data),
  createSchemaVersion: (id, payload) => client.post(`/api/schemas/${id}/versions/`, payload).then((r) => r.data),

  // Demo loader
  loadDemoData: () => client.post('/api/demo/load/').then((r) => r.data),
};
