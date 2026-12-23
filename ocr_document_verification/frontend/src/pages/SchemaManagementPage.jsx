import React, { useEffect, useState } from 'react';
import { Plus, Trash2 } from 'lucide-react';
import { api } from '../services/api';

const FIELD_TYPES = [
  'text',
  'identifier',
  'date',
  'currency_amount',
  'number',
  'currency',
  'email',
  'phone',
];

const emptyField = () => ({
  name: '',
  label: '',
  type: 'text',
  required: false,
  fuzzy: false,
  aliases: '',
});

export default function SchemaManagementPage() {
  const [schemas, setSchemas] = useState([]);
  const [selected, setSelected] = useState(null);
  const [creating, setCreating] = useState(false);

  const [name, setName] = useState('');
  const [version, setVersion] = useState('1.0.0');
  const [description, setDescription] = useState('');
  const [fields, setFields] = useState([emptyField()]);
  const [error, setError] = useState('');
  const [success, setSuccess] = useState('');

  const loadSchemas = async () => {
    try {
      const data = await api.getSchemas();
      const list = data.schemas || [];
      setSchemas(list);
      if (list.length && !selected) setSelected(list[0]);
    } catch (err) {
      setError(err.message);
    }
  };

  useEffect(() => {
    loadSchemas();
  }, []);

  const updateField = (idx, key, val) => {
    setFields((prev) => prev.map((f, i) => (i === idx ? { ...f, [key]: val } : f)));
  };

  const handleCreate = async (e) => {
    e.preventDefault();
    setError('');
    setSuccess('');
    try {
      const created = await api.createSchema({
        name,
        version,
        description,
        document_type: 'custom',
        fields: fields.map((f) => ({
          ...f,
          aliases: f.aliases
            .split(',')
            .map((a) => a.trim())
            .filter(Boolean),
        })),
      });
      setSuccess(`Schema "${created.name}" (v${created.version}) created successfully.`);
      setCreating(false);
      setName('');
      setDescription('');
      setVersion('1.0.0');
      setFields([emptyField()]);
      await loadSchemas();
      setSelected(created);
    } catch (err) {
      setError(err.message);
    }
  };

  return (
    <div className="stack">
      <div className="card">
        <div className="card-header" style={{ marginBottom: 0 }}>
          <div>
            <h3 className="card-title">Schema Management</h3>
            <p className="card-subtitle">Inspect built-in validation schemas or create custom field schemas with aliases.</p>
          </div>
          <button
            type="button"
            className="btn btn-primary btn-sm"
            onClick={() => {
              setCreating((v) => !v);
              setError('');
              setSuccess('');
            }}
          >
            <Plus size={15} /> {creating ? 'Close Builder' : 'New Custom Schema'}
          </button>
        </div>
      </div>

      {error && <div className="banner banner-red">{error}</div>}
      {success && <div className="banner banner-green">{success}</div>}

      {creating && (
        <form className="card stack" onSubmit={handleCreate}>
          <h3 className="card-title">Create Custom Schema</h3>
          <div className="grid-3">
            <div className="form-group">
              <label className="form-label">Schema Name</label>
              <input className="input" required value={name} onChange={(e) => setName(e.target.value)} placeholder="e.g., Delivery Note" />
            </div>
            <div className="form-group">
              <label className="form-label">Version</label>
              <input className="input" required value={version} onChange={(e) => setVersion(e.target.value)} />
            </div>
            <div className="form-group">
              <label className="form-label">Description</label>
              <input className="input" value={description} onChange={(e) => setDescription(e.target.value)} placeholder="Short schema description" />
            </div>
          </div>

          <div className="stack" style={{ gap: 10 }}>
            <div className="row-actions" style={{ justifyContent: 'space-between' }}>
              <label className="form-label">Schema Fields</label>
              <button type="button" className="btn btn-secondary btn-sm" onClick={() => setFields((prev) => [...prev, emptyField()])}>
                <Plus size={13} /> Add Field
              </button>
            </div>
            {fields.map((f, idx) => (
              <div
                key={idx}
                style={{
                  display: 'grid',
                  gridTemplateColumns: '1.2fr 1.2fr 1fr 1.6fr auto auto auto',
                  gap: 10,
                  alignItems: 'center',
                  background: '#f8fafc',
                  padding: 10,
                  borderRadius: 8,
                  border: '1px solid #e2e8f0',
                }}
              >
                <input className="input" required placeholder="field_name" value={f.name} onChange={(e) => updateField(idx, 'name', e.target.value)} />
                <input className="input" placeholder="Display Label" value={f.label} onChange={(e) => updateField(idx, 'label', e.target.value)} />
                <select className="select" value={f.type} onChange={(e) => updateField(idx, 'type', e.target.value)}>
                  {FIELD_TYPES.map((t) => <option key={t} value={t}>{t}</option>)}
                </select>
                <input className="input" placeholder="Aliases (comma separated)" value={f.aliases} onChange={(e) => updateField(idx, 'aliases', e.target.value)} />
                <label style={{ fontSize: 12, display: 'flex', gap: 4, alignItems: 'center' }}>
                  <input type="checkbox" checked={f.required} onChange={(e) => updateField(idx, 'required', e.target.checked)} /> Req
                </label>
                <label style={{ fontSize: 12, display: 'flex', gap: 4, alignItems: 'center' }}>
                  <input type="checkbox" checked={f.fuzzy} onChange={(e) => updateField(idx, 'fuzzy', e.target.checked)} /> Fuzzy
                </label>
                <button
                  type="button"
                  className="btn btn-secondary btn-sm"
                  disabled={fields.length === 1}
                  onClick={() => setFields((prev) => prev.filter((_, i) => i !== idx))}
                >
                  <Trash2 size={13} />
                </button>
              </div>
            ))}
          </div>

          <div className="row-actions">
            <button type="submit" className="btn btn-primary">Save Schema</button>
          </div>
        </form>
      )}

      <div className="grid-2" style={{ gridTemplateColumns: '320px minmax(0, 1fr)' }}>
        <div className="card">
          <h4 className="card-title" style={{ marginBottom: 12 }}>Available Schemas</h4>
          <div className="stack" style={{ gap: 8 }}>
            {schemas.map((s) => (
              <button
                key={s.slug}
                type="button"
                onClick={() => setSelected(s)}
                style={{
                  textAlign: 'left',
                  padding: '12px 14px',
                  borderRadius: 10,
                  cursor: 'pointer',
                  border: selected?.slug === s.slug ? '1.5px solid #2563eb' : '1px solid #e2e8f0',
                  background: selected?.slug === s.slug ? '#eff6ff' : '#fff',
                }}
              >
                <div style={{ fontWeight: 700, fontSize: 14, color: '#0f172a' }}>{s.name}</div>
                <div style={{ fontSize: 12, color: '#64748b', marginTop: 3 }}>
                  v{s.version} · {(s.fields || []).length} fields · {s.is_builtin ? 'Built-in' : 'Custom'}
                </div>
              </button>
            ))}
          </div>
        </div>

        <div className="card">
          {!selected ? (
            <div className="empty-state">Select a schema to view its field rules.</div>
          ) : (
            <div className="stack">
              <div className="card-header" style={{ marginBottom: 0 }}>
                <div>
                  <h3 className="card-title">{selected.name} (v{selected.version})</h3>
                  <p className="card-subtitle">{selected.description}</p>
                </div>
                <span className={`badge ${selected.is_builtin ? 'badge-blue' : 'badge-green'}`}>
                  {selected.is_builtin ? 'Built-in' : 'Custom'}
                </span>
              </div>

              <div className="table-wrap">
                <table className="table">
                  <thead>
                    <tr>
                      <th>Canonical Field</th>
                      <th>Type</th>
                      <th>Required</th>
                      <th>Aliases</th>
                      <th>Expected Format</th>
                    </tr>
                  </thead>
                  <tbody>
                    {(selected.fields || []).map((f) => (
                      <tr key={f.name}>
                        <td>
                          <strong>{f.label}</strong>
                          <span className="raw-subtext">{f.name}</span>
                        </td>
                        <td><span className="badge badge-slate">{f.type}</span></td>
                        <td>{f.required ? <span className="badge badge-red">Required</span> : <span className="badge badge-slate">Optional</span>}</td>
                        <td style={{ fontSize: 12.5 }}>{(f.aliases || []).join(', ') || '—'}</td>
                        <td style={{ fontSize: 12.5, color: '#475569' }}>{f.expected_format}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>

              {(selected.business_rules || []).length > 0 && (
                <div>
                  <h4 className="card-title" style={{ marginBottom: 8 }}>Business Rules</h4>
                  <ul style={{ margin: 0, paddingLeft: 18, fontSize: 13.5, color: '#334155' }}>
                    {selected.business_rules.map((r) => (
                      <li key={r.id} style={{ marginBottom: 4 }}>
                        <strong>{r.id}</strong> ({r.severity}): {r.description}
                      </li>
                    ))}
                  </ul>
                </div>
              )}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
