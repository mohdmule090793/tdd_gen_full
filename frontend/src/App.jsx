import { useState, useEffect, useRef } from 'react';
import { 
  Cpu, 
  FileText, 
  UploadCloud, 
  FileCode, 
  Settings, 
  CheckCircle, 
  AlertTriangle, 
  Trash2, 
  Eye, 
  EyeOff, 
  Sparkles,
  Layers,
  ArrowRight
} from 'lucide-react';
import './App.css';

function App() {
  // --- Persistent AI Config States (from localStorage) ---
  const [apiKey, setApiKey] = useState(() => localStorage.getItem('tdd_api_key') || '');
  const [modelName, setModelName] = useState(() => localStorage.getItem('tdd_model_name') || 'openrouter/free');
  const [baseUrl, setBaseUrl] = useState(() => localStorage.getItem('tdd_base_url') || 'https://openrouter.ai/api/v1/chat/completions');
  
  const [showKey, setShowKey] = useState(false);

  // --- Upload States ---
  const [xmlFiles, setXmlFiles] = useState([]);
  const [descFile, setDescFile] = useState(null);
  const [refDocxFile, setRefDocxFile] = useState(null);
  const [useReference, setUseReference] = useState(false);

  // --- Drag and Drop States ---
  const [dragXml, setDragXml] = useState(false);
  const [dragDesc, setDragDesc] = useState(false);
  const [dragRef, setDragRef] = useState(false);

  // --- Operations States ---
  const [loading, setLoading] = useState(false);
  const [progressMsg, setProgressMsg] = useState('');
  const [error, setError] = useState(null);
  const [success, setSuccess] = useState(null);

  // --- Refs ---
  const xmlInputRef = useRef(null);
  const descInputRef = useRef(null);
  const refInputRef = useRef(null);

  // --- Save Config to LocalStorage ---
  useEffect(() => {
    localStorage.setItem('tdd_api_key', apiKey);
  }, [apiKey]);

  useEffect(() => {
    localStorage.setItem('tdd_model_name', modelName);
  }, [modelName]);

  useEffect(() => {
    localStorage.setItem('tdd_base_url', baseUrl);
  }, [baseUrl]);

  // --- XML File Handlers ---
  const handleXmlFiles = (files) => {
    const validFiles = Array.from(files).filter(file => file.name.endsWith('.xml'));
    if (validFiles.length === 0) return;
    
    setXmlFiles(prev => {
      // Avoid duplicate names
      const existingNames = new Set(prev.map(f => f.name));
      const newFiles = validFiles.filter(f => !existingNames.has(f.name));
      return [...prev, ...newFiles];
    });
    setError(null);
  };

  const removeXmlFile = (indexToRemove) => {
    setXmlFiles(prev => prev.filter((_, idx) => idx !== indexToRemove));
  };

  // --- Drag & Drop Helpers ---
  const handleDrag = (e, setDragState) => {
    e.preventDefault();
    e.stopPropagation();
    if (e.type === "dragenter" || e.type === "dragover") {
      setDragState(true);
    } else if (e.type === "dragleave") {
      setDragState(false);
    }
  };

  const handleDrop = (e, setDragState, fileHandler) => {
    e.preventDefault();
    e.stopPropagation();
    setDragState(false);
    if (e.dataTransfer.files && e.dataTransfer.files.length > 0) {
      fileHandler(e.dataTransfer.files);
    }
  };

  // --- Submit Handler (TDD Generation) ---
  const handleGenerate = async (e) => {
    e.preventDefault();
    if (xmlFiles.length === 0) {
      setError('Please upload at least one Boomi XML file.');
      return;
    }
    
    setLoading(true);
    setError(null);
    setSuccess(null);
    setProgressMsg('Parsing XML processes and extracting metadata...');

    try {
      const formData = new FormData();
      
      // Append multiple XMLs
      xmlFiles.forEach(file => {
        formData.append('xmls', file);
      });

      // Description (optional)
      if (descFile) {
        formData.append('description', descFile);
        setProgressMsg('Uploading XMLs and description...');
      } else {
        setProgressMsg('Uploading XMLs...');
      }

      // Reference TDD Docx (optional)
      if (useReference && refDocxFile) {
        formData.append('reference_docx', refDocxFile);
      }

      // AI Settings
      if (apiKey.trim()) {
        formData.append('api_key', apiKey.trim());
      }
      if (modelName.trim()) {
        formData.append('model_name', modelName.trim());
      }
      if (baseUrl.trim()) {
        formData.append('base_url', baseUrl.trim());
      }

      setProgressMsg('Backend generating Technical Design Document. Please wait, AI content generation in progress...');

      const response = await fetch('http://localhost:8000/generate', {
        method: 'POST',
        body: formData,
      });

      if (!response.ok) {
        const errData = await response.json().catch(() => ({ detail: 'Unknown error occurred on the server.' }));
        throw new Error(errData.detail || errData.error || `HTTP ${response.status}: Failed to generate TDD.`);
      }

      setProgressMsg('TDD generation complete. Formatting bundle download...');

      // Handle file download
      const blob = await response.blob();
      const contentDisposition = response.headers.get('Content-Disposition');
      
      let filename = 'TDD_Generated_Bundle.zip';
      if (contentDisposition) {
        const matches = /filename="?([^"]+)"?/.exec(contentDisposition);
        if (matches && matches[1]) {
          filename = matches[1];
        }
      } else {
        // Fallback: If returned content is docx, name it .docx
        if (blob.type === 'application/vnd.openxmlformats-officedocument.wordprocessingml.document') {
          filename = 'TDD_Generated.docx';
        }
      }

      const downloadUrl = window.URL.createObjectURL(blob);
      const link = document.createElement('a');
      link.href = downloadUrl;
      link.setAttribute('download', filename);
      document.body.appendChild(link);
      link.click();
      
      // Cleanup
      link.parentNode.removeChild(link);
      window.URL.revokeObjectURL(downloadUrl);

      setSuccess(`Success! Generated TDD has been compiled and downloaded as "${filename}".`);
    } catch (err) {
      console.error(err);
      setError(err.message || 'An unexpected error occurred during generation.');
    } finally {
      setLoading(false);
      setProgressMsg('');
    }
  };

  return (
    <div className="app-container">
      {/* Header */}
      <header className="app-header">
        <div className="logo-container">
          <Sparkles className="logo-icon" />
        </div>
        <div className="header-text">
          <h1>Boomi TDD Generator</h1>
          <p>Instantly generate professional, robust Technical Design Documents from your Boomi XML processes.</p>
        </div>
      </header>

      {/* Main Grid */}
      <div className="app-content">
        {/* Left Side: Settings Panel */}
        <section className="settings-panel-wrapper">
          <h2 className="section-title">
            <Settings /> AI Orchestrator Settings
          </h2>
          
          <form onSubmit={(e) => e.preventDefault()}>
            <div className="form-group">
              <label htmlFor="apiKey">OpenRouter API Key (Optional)</label>
              <div className="input-wrapper">
                <Cpu className="input-icon" />
                <input
                  type={showKey ? "text" : "password"}
                  id="apiKey"
                  className="form-control"
                  placeholder="sk-or-v1-..."
                  value={apiKey}
                  onChange={(e) => setApiKey(e.target.value)}
                />
                <button
                  type="button"
                  style={{
                    position: 'absolute',
                    right: '10px',
                    background: 'none',
                    border: 'none',
                    color: 'var(--text-muted)',
                    cursor: 'pointer'
                  }}
                  onClick={() => setShowKey(!showKey)}
                  title={showKey ? "Hide API Key" : "Show API Key"}
                >
                  {showKey ? <EyeOff size={16} /> : <Eye size={16} />}
                </button>
              </div>
            </div>

            <div className="form-group">
              <label htmlFor="modelName">Model Identifier</label>
              <div className="input-wrapper">
                <Layers className="input-icon" />
                <input
                  type="text"
                  id="modelName"
                  className="form-control"
                  placeholder="e.g., openrouter/free"
                  value={modelName}
                  onChange={(e) => setModelName(e.target.value)}
                  required
                />
              </div>
            </div>

            <div className="form-group">
              <label htmlFor="baseUrl">API Base URL</label>
              <div className="input-wrapper">
                <FileCode className="input-icon" />
                <input
                  type="text"
                  id="baseUrl"
                  className="form-control"
                  placeholder="https://openrouter.ai/api/v1/..."
                  value={baseUrl}
                  onChange={(e) => setBaseUrl(e.target.value)}
                  required
                />
              </div>
            </div>
          </form>
          
          <div style={{ marginTop: '2rem', padding: '1rem', background: 'rgba(255,255,255,0.02)', borderRadius: '12px', border: '1px solid var(--panel-border)', fontSize: '0.8rem', color: 'var(--text-secondary)' }}>
            <h4 style={{ color: 'var(--text-primary)', marginBottom: '0.5rem', display: 'flex', alignItems: 'center', gap: '4px' }}>
              <CheckCircle size={14} style={{ color: 'var(--primary)' }} /> Settings Saved Locally
            </h4>
            These values are preserved securely in your browser's local storage and are sent to the local FastAPI backend.
          </div>
        </section>

        {/* Right Side: Upload and Generator Actions */}
        <section className="upload-panel-wrapper">
          <h2 className="section-title">
            <UploadCloud /> Upload Inputs
          </h2>

          <div className="upload-grid">
            {/* Boomi XMLs Upload Dropzone (Multiple) */}
            <div>
              <div 
                className={`dropzone ${dragXml ? 'drag-active' : ''}`}
                onDragEnter={(e) => handleDrag(e, setDragXml)}
                onDragLeave={(e) => handleDrag(e, setDragXml)}
                onDragOver={(e) => handleDrag(e, setDragXml)}
                onDrop={(e) => handleDrop(e, setDragXml, handleXmlFiles)}
                onClick={() => xmlInputRef.current?.click()}
              >
                <UploadCloud className="dropzone-icon" />
                <div className="dropzone-text">
                  <h3>Boomi XML Processes *</h3>
                  <p>Drag & Drop or click to upload one or more files</p>
                </div>
                <input
                  ref={xmlInputRef}
                  type="file"
                  multiple
                  accept=".xml"
                  style={{ display: 'none' }}
                  onChange={(e) => handleXmlFiles(e.target.files)}
                />
              </div>
              
              {/* XML Badges List */}
              {xmlFiles.length > 0 && (
                <div className="file-list">
                  {xmlFiles.map((file, idx) => (
                    <div className="file-badge" key={idx}>
                      <span className="file-badge-name" title={file.name}>{file.name}</span>
                      <button 
                        type="button" 
                        className="file-badge-remove" 
                        onClick={(e) => {
                          e.stopPropagation();
                          removeXmlFile(idx);
                        }}
                      >
                        <Trash2 size={12} />
                      </button>
                    </div>
                  ))}
                </div>
              )}
            </div>

            {/* Description File Dropzone (Single) */}
            <div>
              <div 
                className={`dropzone ${dragDesc ? 'drag-active' : ''}`}
                style={{ padding: '1.25rem 1.5rem', minHeight: 'auto' }}
                onDragEnter={(e) => handleDrag(e, setDragDesc)}
                onDragLeave={(e) => handleDrag(e, setDragDesc)}
                onDragOver={(e) => handleDrag(e, setDragDesc)}
                onDrop={(e) => handleDrop(e, setDragDesc, (files) => { if (files[0]) setDescFile(files[0]); setError(null); })}
                onClick={() => descInputRef.current?.click()}
              >
                <FileText className="dropzone-icon" style={{ width: '28px', height: '28px', padding: '4px' }} />
                <div className="dropzone-text">
                  <h3 style={{ fontSize: '0.875rem' }}>Description File (Optional)</h3>
                  <p style={{ fontSize: '0.75rem' }}>Upload <code>description.txt</code> detailing the process flow</p>
                </div>
                <input
                  ref={descInputRef}
                  type="file"
                  accept=".txt"
                  style={{ display: 'none' }}
                  onChange={(e) => { if (e.target.files[0]) setDescFile(e.target.files[0]); setError(null); }}
                />
              </div>
              
              {descFile && (
                <div className="file-list">
                  <div className="file-badge" style={{ borderColor: 'rgba(34, 211, 238, 0.3)', background: 'rgba(34, 211, 238, 0.05)' }}>
                    <span className="file-badge-name" style={{ color: '#22d3ee' }} title={descFile.name}>{descFile.name}</span>
                    <button 
                      type="button" 
                      className="file-badge-remove" 
                      onClick={(e) => {
                        e.stopPropagation();
                        setDescFile(null);
                      }}
                    >
                      <Trash2 size={12} />
                    </button>
                  </div>
                </div>
              )}
            </div>

            {/* Preserved Reference Document Toggle and Input */}
            <div style={{ display: 'flex', flexDirection: 'column', gap: '0.75rem' }}>
              <label className="reference-toggle">
                <input 
                  type="checkbox" 
                  checked={useReference} 
                  onChange={(e) => setUseReference(e.target.checked)} 
                />
                <span>Include Reference TDD for Section Preservation</span>
              </label>

              {useReference && (
                <div 
                  className={`dropzone ${dragRef ? 'drag-active' : ''}`}
                  style={{ padding: '1.25rem 1.5rem', minHeight: 'auto', borderStyle: 'solid' }}
                  onDragEnter={(e) => handleDrag(e, setDragRef)}
                  onDragLeave={(e) => handleDrag(e, setDragRef)}
                  onDragOver={(e) => handleDrag(e, setDragRef)}
                  onDrop={(e) => handleDrop(e, setDragRef, (files) => { if (files[0] && files[0].name.endsWith('.docx')) setRefDocxFile(files[0]); setError(null); })}
                  onClick={() => refInputRef.current?.click()}
                >
                  <FileText className="dropzone-icon" style={{ width: '28px', height: '28px', padding: '4px', color: '#10b981', background: 'rgba(16,185,129,0.08)' }} />
                  <div className="dropzone-text">
                    <h3 style={{ fontSize: '0.875rem' }}>Reference .docx Template</h3>
                    <p style={{ fontSize: '0.75rem' }}>Upload your previous TDD .docx to merge preserved sections</p>
                  </div>
                  <input
                    ref={refInputRef}
                    type="file"
                    accept=".docx"
                    style={{ display: 'none' }}
                    onChange={(e) => { if (e.target.files[0]) setRefDocxFile(e.target.files[0]); setError(null); }}
                  />
                </div>
              )}
              
              {useReference && refDocxFile && (
                <div className="file-list">
                  <div className="file-badge" style={{ borderColor: 'rgba(16, 185, 129, 0.3)', background: 'rgba(16, 185, 129, 0.05)' }}>
                    <span className="file-badge-name" style={{ color: '#10b981' }} title={refDocxFile.name}>{refDocxFile.name}</span>
                    <button 
                      type="button" 
                      className="file-badge-remove" 
                      onClick={(e) => {
                        e.stopPropagation();
                        setRefDocxFile(null);
                      }}
                    >
                      <Trash2 size={12} />
                    </button>
                  </div>
                </div>
              )}
            </div>

          </div>
        </section>
      </div>

      {/* Action / Trigger Generation */}
      <section className="actions-container">
        <button
          type="button"
          className="btn-generate"
          disabled={loading || xmlFiles.length === 0}
          onClick={handleGenerate}
        >
          {loading ? (
            <>
              <div className="spinner"></div>
              <span>Generating TDD...</span>
            </>
          ) : (
            <>
              <span>Generate Technical Design Document</span>
              <ArrowRight size={18} />
            </>
          )}
        </button>

        {/* Loading Progress Notification */}
        {loading && progressMsg && (
          <div className="status-panel success" style={{ background: 'rgba(139, 92, 246, 0.08)', borderColor: 'rgba(139, 92, 246, 0.2)' }}>
            <Sparkles className="status-panel-icon" style={{ color: 'var(--primary)', animation: 'spin 2s linear infinite' }} />
            <div className="status-panel-text">
              <div className="status-panel-title" style={{ color: '#c084fc' }}>AI Generation Pipeline Active</div>
              <div>{progressMsg}</div>
            </div>
          </div>
        )}

        {/* Error Notification */}
        {error && (
          <div className="status-panel error">
            <AlertTriangle className="status-panel-icon" />
            <div className="status-panel-text">
              <div className="status-panel-title">Generation Failed</div>
              <div>{error}</div>
            </div>
          </div>
        )}

        {/* Success Notification */}
        {success && (
          <div className="status-panel success">
            <CheckCircle className="status-panel-icon" />
            <div className="status-panel-text">
              <div className="status-panel-title">TDD Compiled Successfully</div>
              <div>{success}</div>
            </div>
          </div>
        )}
      </section>
    </div>
  );
}

export default App;
