import React, { useEffect, useRef, useState } from 'react';
import { FileText, Image as ImageIcon, RefreshCw, Trash2, UploadCloud } from 'lucide-react';

const ACCEPTED = '.pdf,.png,.jpg,.jpeg,.docx,.txt';

function formatBytes(bytes) {
  if (!bytes && bytes !== 0) return '';
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

export default function FileDropZone({
  title,
  subtitle,
  file,
  onSelectFile,
  onRemove,
  badgeLabel,
  badgeClass = 'badge-blue',
  disabled = false,
}) {
  const inputRef = useRef(null);
  const [dragActive, setDragActive] = useState(false);
  const [previewUrl, setPreviewUrl] = useState(null);
  const [textPreview, setTextPreview] = useState('');

  useEffect(() => {
    setTextPreview('');
    if (!file) {
      setPreviewUrl(null);
      return;
    }

    const name = file.name.toLowerCase();
    if (name.endsWith('.txt')) {
      const reader = new FileReader();
      reader.onload = (e) => setTextPreview(String(e.target.result || ''));
      reader.readAsText(file);
      setPreviewUrl(null);
      return;
    }

    const url = URL.createObjectURL(file);
    setPreviewUrl(url);
    return () => URL.revokeObjectURL(url);
  }, [file]);

  const handleFiles = (files) => {
    if (!files || !files.length || disabled) return;
    onSelectFile(files[0]);
  };

  const ext = file ? file.name.slice(file.name.lastIndexOf('.')).toLowerCase() : '';
  const isImage = ['.png', '.jpg', '.jpeg'].includes(ext);
  const isPdf = ext === '.pdf';
  const isTxt = ext === '.txt';

  return (
    <div className="card">
      <div className="card-header">
        <div>
          <h3 className="card-title">{title}</h3>
          <p className="card-subtitle">{subtitle}</p>
        </div>
        <span className={`badge ${badgeClass}`}>{badgeLabel}</span>
      </div>

      <input
        ref={inputRef}
        type="file"
        accept={ACCEPTED}
        style={{ display: 'none' }}
        onChange={(e) => {
          handleFiles(e.target.files);
          e.target.value = '';
        }}
      />

      {!file ? (
        <div
          className={`dropzone ${dragActive ? 'drag-active' : ''}`}
          onClick={() => !disabled && inputRef.current?.click()}
          onDragOver={(e) => {
            e.preventDefault();
            if (!disabled) setDragActive(true);
          }}
          onDragLeave={() => setDragActive(false)}
          onDrop={(e) => {
            e.preventDefault();
            setDragActive(false);
            handleFiles(e.dataTransfer.files);
          }}
        >
          <UploadCloud size={38} color="#2563eb" />
          <div style={{ fontWeight: 700, fontSize: 15 }}>
            Drag &amp; drop document here, or click to browse
          </div>
          <div style={{ fontSize: 12.5, color: '#64748b' }}>
            Supported: PDF, PNG, JPG, JPEG, DOCX, TXT (max 20 MB)
          </div>
        </div>
      ) : (
        <div className="dropzone-preview">
          <div className="dropzone-meta">
            <div style={{ display: 'flex', alignItems: 'center', gap: 10, minWidth: 0 }}>
              {isImage ? <ImageIcon size={20} color="#2563eb" /> : <FileText size={20} color="#2563eb" />}
              <div style={{ minWidth: 0 }}>
                <div
                  style={{
                    fontWeight: 700,
                    fontSize: 13.5,
                    whiteSpace: 'nowrap',
                    overflow: 'hidden',
                    textOverflow: 'ellipsis',
                  }}
                  title={file.name}
                >
                  {file.name}
                </div>
                <div style={{ fontSize: 12, color: '#64748b' }}>
                  {formatBytes(file.size)} · {ext.replace('.', '').toUpperCase()}
                </div>
              </div>
            </div>
            <div className="row-actions">
              <button
                type="button"
                className="btn btn-secondary btn-sm"
                onClick={() => inputRef.current?.click()}
                disabled={disabled}
              >
                <RefreshCw size={13} /> Replace
              </button>
              <button
                type="button"
                className="btn btn-secondary btn-sm"
                onClick={onRemove}
                disabled={disabled}
              >
                <Trash2 size={13} /> Remove
              </button>
            </div>
          </div>

          {isImage && previewUrl && (
            <img src={previewUrl} alt={file.name} className="preview-img" />
          )}
          {isPdf && previewUrl && (
            <iframe src={previewUrl} title={file.name} className="preview-frame" />
          )}
          {isTxt && (
            <pre className="preview-text">{textPreview || '(Empty text file)'}</pre>
          )}
          {!isImage && !isPdf && !isTxt && (
            <div style={{ padding: 26, textAlign: 'center', background: '#fff', color: '#475569' }}>
              <FileText size={32} color="#64748b" />
              <div style={{ fontWeight: 600, marginTop: 8 }}>DOCX Document Ready</div>
              <div style={{ fontSize: 12.5, marginTop: 4 }}>
                Full text will be extracted directly from paragraphs &amp; tables using python-docx.
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
