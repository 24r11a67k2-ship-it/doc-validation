import React, { useEffect, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import {
  AlertCircle,
  CheckCircle2,
  FolderOpen,
  Loader2,
  Play,
  X,
} from 'lucide-react';
import { api } from '../services/api';
import FileDropZone from '../components/FileDropZone';
import ComparisonResultsView from '../components/ComparisonResultsView';

const PIPELINE_STEPS = [
  { key: 'upload', label: '1. Upload Documents' },
  { key: 'extract', label: '2. OCR & Field Extraction' },
  { key: 'validate', label: '3. Normalize & Validate' },
  { key: 'compare', label: '4. Compare Field by Field' },
];

export default function DocumentComparisonPage() {
  const [searchParams, setSearchParams] = useSearchParams();
  const [schemas, setSchemas] = useState([]);
  const [selectedSchema, setSelectedSchema] = useState('invoice');
  const [fuzzyThreshold, setFuzzyThreshold] = useState(85);

  const [docA, setDocA] = useState(null);
  const [docB, setDocB] = useState(null);

  const [running, setRunning] = useState(false);
  const [stepStates, setStepStates] = useState({
    upload: 'idle',
    extract: 'idle',
    validate: 'idle',
    compare: 'idle',
  });
  const [error, setError] = useState('');
  const [resultRecord, setResultRecord] = useState(null);

  const [sampleModalOpen, setSampleModalOpen] = useState(false);
  const [samples, setSamples] = useState([]);
  const [samplesLoading, setSamplesLoading] = useState(false);

  useEffect(() => {
    api.getSchemas().then((data) => {
      const list = data.schemas || [];
      setSchemas(list);
      if (list.length && !list.some((s) => s.slug === selectedSchema)) {
        setSelectedSchema(list[0].slug);
      }
    }).catch(() => {});
  }, []);

  useEffect(() => {
    const existingId = searchParams.get('id');
    if (existingId) {
      api.getComparison(existingId)
        .then((rec) => setResultRecord(rec))
        .catch((err) => setError(err.message));
    }
  }, [searchParams]);

  const setStep = (key, state) =>
    setStepStates((prev) => ({ ...prev, [key]: state }));

  const runPipelineFromId = async (compId) => {
    setStep('upload', 'done');

    setStep('extract', 'active');
    await api.extractComparison(compId);
    setStep('extract', 'done');

    setStep('validate', 'active');
    await api.validateComparison(compId);
    setStep('validate', 'done');

    setStep('compare', 'active');
    const compared = await api.compareComparison(compId, fuzzyThreshold);
    setStep('compare', 'done');

    setResultRecord(compared);
    setSearchParams({ id: compared.id });
  };

  const handleCompare = async () => {
    if (!docA || !docB) return;
    setError('');
    setRunning(true);
    setResultRecord(null);
    setStepStates({ upload: 'active', extract: 'idle', validate: 'idle', compare: 'idle' });

    try {
      const uploaded = await api.uploadComparison(docA, docB, selectedSchema, fuzzyThreshold);
      await runPipelineFromId(uploaded.id);
    } catch (err) {
      setError(err.message);
      setStepStates((prev) => {
        const next = { ...prev };
        Object.keys(next).forEach((k) => {
          if (next[k] === 'active') next[k] = 'error';
        });
        return next;
      });
    } finally {
      setRunning(false);
    }
  };

  const openSampleModal = async () => {
    setSampleModalOpen(true);
    setSamplesLoading(true);
    try {
      const data = await api.getSamples();
      setSamples(data.samples || []);
    } catch (err) {
      setError(err.message);
    } finally {
      setSamplesLoading(false);
    }
  };

  const handleLoadSample = async (sample) => {
    setSampleModalOpen(false);
    setError('');
    setRunning(true);
    setResultRecord(null);
    setSelectedSchema(sample.schema_slug);
    setStepStates({ upload: 'active', extract: 'idle', validate: 'idle', compare: 'idle' });
    try {
      const uploaded = await api.loadSample(sample.id, fuzzyThreshold);
      await runPipelineFromId(uploaded.id);
    } catch (err) {
      setError(err.message);
      setStepStates((prev) => {
        const next = { ...prev };
        Object.keys(next).forEach((k) => {
          if (next[k] === 'active') next[k] = 'error';
        });
        return next;
      });
    } finally {
      setRunning(false);
    }
  };

  const handleStartNew = () => {
    setResultRecord(null);
    setDocA(null);
    setDocB(null);
    setError('');
    setStepStates({ upload: 'idle', extract: 'idle', validate: 'idle', compare: 'idle' });
    setSearchParams({});
  };

  return (
    <div className="stack">
      {!resultRecord && (
        <>
          {/* Schema Selector & Controls */}
          <div className="card">
            <div className="row-actions" style={{ justifyContent: 'space-between', alignItems: 'flex-end' }}>
              <div className="row-actions" style={{ alignItems: 'flex-end', flex: 1 }}>
                <div className="form-group" style={{ minWidth: 260, flex: '0 1 320px' }}>
                  <label className="form-label">Document Type / Schema</label>
                  <select
                    className="select"
                    value={selectedSchema}
                    onChange={(e) => setSelectedSchema(e.target.value)}
                    disabled={running}
                  >
                    {schemas.map((s) => (
                      <option key={s.slug} value={s.slug}>
                        {s.name} (v{s.version}){s.is_builtin ? '' : ' — Custom'}
                      </option>
                    ))}
                  </select>
                </div>

                <div className="form-group" style={{ width: 220 }}>
                  <label className="form-label">
                    Fuzzy Review Threshold: <strong>{fuzzyThreshold}%</strong>
                  </label>
                  <input
                    type="range"
                    min="50"
                    max="99"
                    value={fuzzyThreshold}
                    onChange={(e) => setFuzzyThreshold(Number(e.target.value))}
                    disabled={running}
                  />
                </div>
              </div>

              <button
                type="button"
                className="btn btn-secondary"
                onClick={openSampleModal}
                disabled={running}
              >
                <FolderOpen size={16} /> Load Sample Documents
              </button>
            </div>
          </div>

          {/* Side-by-side Upload Zones */}
          <div className="grid-2">
            <FileDropZone
              title="Document A — Reference Document"
              subtitle="Trusted source / ground-truth document"
              file={docA}
              onSelectFile={setDocA}
              onRemove={() => setDocA(null)}
              badgeLabel="REFERENCE"
              badgeClass="badge-blue"
              disabled={running}
            />
            <FileDropZone
              title="Document B — Verification Document"
              subtitle="Candidate document to verify against Document A"
              file={docB}
              onSelectFile={setDocB}
              onRemove={() => setDocB(null)}
              badgeLabel="VERIFY"
              badgeClass="badge-slate"
              disabled={running}
            />
          </div>

          {/* Primary CTA */}
          <div className="card" style={{ textAlign: 'center', padding: '22px' }}>
            <button
              type="button"
              className="btn btn-primary-lg"
              disabled={!docA || !docB || running}
              onClick={handleCompare}
            >
              {running ? (
                <>
                  <Loader2 size={18} className="spin" /> Processing Documents...
                </>
              ) : (
                <>
                  <Play size={18} /> Extract, Validate &amp; Compare
                </>
              )}
            </button>
            {(!docA || !docB) && (
              <div style={{ fontSize: 12.5, color: '#64748b', marginTop: 10 }}>
                Upload both Document A and Document B (or load a sample pair) to enable verification.
              </div>
            )}
          </div>
        </>
      )}

      {/* Pipeline Progress */}
      {(running || Object.values(stepStates).some((s) => s !== 'idle')) && !resultRecord && (
        <div className="card">
          <div className="card-header" style={{ marginBottom: 10 }}>
            <h3 className="card-title">Processing Progress (Document A &amp; Document B)</h3>
          </div>
          <div className="stepper">
            {PIPELINE_STEPS.map((st) => {
              const state = stepStates[st.key];
              return (
                <div
                  key={st.key}
                  className={`step-pill ${state === 'active' ? 'active' : state === 'done' ? 'done' : state === 'error' ? 'error' : ''}`}
                >
                  {state === 'active' && <Loader2 size={14} className="spin" />}
                  {state === 'done' && <CheckCircle2 size={14} />}
                  {state === 'error' && <AlertCircle size={14} />}
                  <span>{st.label}</span>
                </div>
              );
            })}
          </div>
        </div>
      )}

      {error && (
        <div className="banner banner-red">
          <AlertCircle size={18} style={{ flexShrink: 0, marginTop: 2 }} />
          <div>{error}</div>
        </div>
      )}

      {resultRecord && (
        <ComparisonResultsView record={resultRecord} onStartNew={handleStartNew} />
      )}

      {/* Sample Documents Modal */}
      {sampleModalOpen && (
        <div className="modal-backdrop" onClick={() => setSampleModalOpen(false)}>
          <div className="modal-card" onClick={(e) => e.stopPropagation()}>
            <div className="card-header">
              <div>
                <h3 className="card-title">Load Sample Document Pair</h3>
                <p className="card-subtitle">
                  Real files from <code>sample_documents/</code> processed through the live backend pipeline.
                </p>
              </div>
              <button
                type="button"
                className="btn btn-secondary btn-sm"
                onClick={() => setSampleModalOpen(false)}
              >
                <X size={15} />
              </button>
            </div>

            {samplesLoading ? (
              <div className="empty-state">
                <Loader2 size={20} className="spin" /> Loading sample pairs...
              </div>
            ) : samples.length === 0 ? (
              <div className="empty-state">
                No sample pairs found in <code>sample_documents/</code>.
              </div>
            ) : (
              <div className="stack" style={{ gap: 10 }}>
                {samples.map((s) => (
                  <div className="sample-item" key={s.id}>
                    <div style={{ minWidth: 0 }}>
                      <div style={{ fontWeight: 700, fontSize: 14, display: 'flex', alignItems: 'center', gap: 8 }}>
                        {s.title}
                        {s.requires_ocr && <span className="badge badge-orange">Requires Tesseract OCR</span>}
                      </div>
                      <div style={{ fontSize: 12.5, color: '#475569', marginTop: 3 }}>
                        {s.description}
                      </div>
                      <div style={{ fontSize: 11.5, color: '#64748b', marginTop: 4 }}>
                        {s.doc_a_name} vs {s.doc_b_name} · schema: <strong>{s.schema_slug}</strong>
                      </div>
                    </div>
                    <button
                      type="button"
                      className="btn btn-primary btn-sm"
                      onClick={() => handleLoadSample(s)}
                    >
                      Run
                    </button>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
