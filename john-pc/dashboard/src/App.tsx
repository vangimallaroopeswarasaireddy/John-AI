import { FormEvent, useCallback, useEffect, useRef, useState } from 'react';

const API = 'http://127.0.0.1:8787';
const WS_URL = 'ws://127.0.0.1:8787/ws/events';

interface SystemStats {
  cpu_percent: number;
  ram_percent: number;
  ram_available_gb: number;
  ram_total_gb: number;
  disk_c_free_gb: number;
  disk_c_total_gb: number;
  battery_percent: number | null;
  power_plugged: boolean | null;
}

interface RouterInfo {
  mode: 'auto' | 'offline' | 'online';
  local_model: string;
  cloud_provider: string;
  cloud_model: string;
  cloud_key_configured: boolean;
  internet_online: boolean;
}

interface AuditRow {
  id: number;
  timestamp_utc: string;
  backend: string;
  tool_name: string;
  outcome_status: string;
  result_preview: string;
}

interface PendingRag {
  id: number;
  title: string;
  url: string;
  fetched_at: string;
}

interface ApprovalItem {
  id: string;
  prompt: string;
}

interface ChatEntry {
  role: 'user' | 'bot';
  text: string;
  backend?: string;
}

export default function App() {
  const [system, setSystem] = useState<SystemStats | null>(null);
  const [router, setRouter] = useState<RouterInfo | null>(null);
  const [updateStatus, setUpdateStatus] = useState<Record<string, unknown> | null>(null);
  const [audit, setAudit] = useState<AuditRow[]>([]);
  const [pendingRag, setPendingRag] = useState<PendingRag[]>([]);
  const [approvals, setApprovals] = useState<ApprovalItem[]>([]);
  const [messages, setMessages] = useState<ChatEntry[]>([]);
  const [input, setInput] = useState('');
  const [sending, setSending] = useState(false);
  const [wsConnected, setWsConnected] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const chatEndRef = useRef<HTMLDivElement | null>(null);

  const loadAll = useCallback(async () => {
    try {
      const [stRes, aRes, rRes] = await Promise.all([
        fetch(`${API}/api/status`),
        fetch(`${API}/api/audit?limit=15`),
        fetch(`${API}/api/knowledge/pending`),
      ]);
      if (!stRes.ok) throw new Error(`API HTTP ${stRes.status}`);
      const st = await stRes.json();
      setSystem(st.system);
      setRouter(st.router);
      setUpdateStatus(st.update_status);
      setApprovals(st.pending_approvals || []);
      setAudit(await aRes.json());
      setPendingRag(await rRes.json());
      setError(null);
    } catch (err) {
      setError(
        err instanceof Error
          ? `Cannot reach api_server.py on 127.0.0.1:8787 (${err.message})`
          : 'Backend unreachable.'
      );
    }
  }, []);

  useEffect(() => {
    loadAll();
    const ws = new WebSocket(WS_URL);
    ws.onopen = () => setWsConnected(true);
    ws.onclose = () => setWsConnected(false);
    ws.onmessage = (ev) => {
      try {
        const data = JSON.parse(ev.data);
        if (data.type === 'telemetry') {
          setSystem(data.system);
          setRouter((prev) => (prev ? { ...prev, mode: data.mode } : prev));
        } else if (data.type === 'approval_requested') {
          setApprovals((prev) => [...prev, data.approval]);
        } else if (data.type === 'approval_resolved') {
          setApprovals((prev) => prev.filter((a) => a.id !== data.id));
        } else if (data.type === 'mode_changed') {
          setRouter((prev) => (prev ? { ...prev, mode: data.mode } : prev));
        } else if (data.type === 'knowledge_updated') {
          loadAll();
        }
      } catch {
        // ignore malformed event
      }
    };
    return () => ws.close();
  }, [loadAll]);

  useEffect(() => {
    chatEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages]);

  const switchMode = async (mode: 'auto' | 'offline' | 'online') => {
    await fetch(`${API}/api/mode`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ mode }),
    });
    setRouter((prev) => (prev ? { ...prev, mode } : prev));
  };

  const sendMessage = async (e: FormEvent) => {
    e.preventDefault();
    const text = input.trim();
    if (!text || sending) return;
    setInput('');
    setSending(true);
    setMessages((prev) => [...prev, { role: 'user', text }]);
    try {
      const res = await fetch(`${API}/api/chat`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ message: text }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || `HTTP ${res.status}`);
      setMessages((prev) => [...prev, { role: 'bot', text: data.reply, backend: data.backend }]);
      if (Array.isArray(data.audit)) setAudit(data.audit);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Chat failed.');
    } finally {
      setSending(false);
    }
  };

  const decideApproval = async (id: string, approved: boolean) => {
    await fetch(`${API}/api/approvals/${id}`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ approved }),
    });
    setApprovals((prev) => prev.filter((a) => a.id !== id));
  };

  const approveAllRag = async () => {
    await fetch(`${API}/api/knowledge/approve-all`, { method: 'POST' });
    loadAll();
  };

  const speak = async (text: string) => {
    await fetch(`${API}/api/voice/speak`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ text }),
    });
  };

  return (
    <div className="app">
      <header className="header">
        <div>
          <h1 className="brand">JOHN PC</h1>
          <div className="sub">
            127.0.0.1:8787 • WS {wsConnected ? 'CONNECTED' : 'OFFLINE'} •{' '}
            {router ? `${router.local_model} / ${router.cloud_provider}` : 'loading'}
          </div>
        </div>
        <div className="row">
          {(['auto', 'offline', 'online'] as const).map((m) => (
            <button
              key={m}
              type="button"
              className={`btn ${router?.mode === m ? 'active' : ''}`}
              onClick={() => switchMode(m)}
            >
              {m.toUpperCase()}
            </button>
          ))}
          <button type="button" className="btn" onClick={loadAll}>
            Refresh
          </button>
        </div>
      </header>

      {error && <div className="error-banner">{error}</div>}

      <section className="grid">
        <div className="panel">
          <div className="label">CPU Usage</div>
          <div className="metric">{system ? `${system.cpu_percent}%` : '—'}</div>
          <div className="hint">i5-13450HX live 1s sample</div>
        </div>
        <div className="panel">
          <div className="label">RAM Usage</div>
          <div className="metric">{system ? `${system.ram_percent}%` : '—'}</div>
          <div className="hint">
            {system ? `${system.ram_available_gb} / ${system.ram_total_gb} GB free` : ''}
          </div>
        </div>
        <div className="panel">
          <div className="label">Disk C:\ Free</div>
          <div className="metric">{system ? `${system.disk_c_free_gb} GB` : '—'}</div>
          <div className="hint">{system ? `of ${system.disk_c_total_gb} GB total` : ''}</div>
        </div>
        <div className="panel">
          <div className="label">Battery</div>
          <div className="metric">
            {system && system.battery_percent !== null ? `${system.battery_percent}%` : 'AC'}
          </div>
          <div className="hint">
            {system?.power_plugged ? 'Plugged in' : 'On battery'}
          </div>
        </div>
      </section>

      {approvals.length > 0 && (
        <section className="panel" style={{ borderColor: 'rgba(251,191,36,0.6)' }}>
          <div className="label" style={{ color: '#fbbf24' }}>
            Pending Human Approval ({approvals.length})
          </div>
          <div className="list">
            {approvals.map((a) => (
              <div key={a.id} className="item row" style={{ justifyContent: 'space-between' }}>
                <span>{a.prompt}</span>
                <div className="row">
                  <button type="button" className="btn ok" onClick={() => decideApproval(a.id, true)}>
                    Approve
                  </button>
                  <button
                    type="button"
                    className="btn danger"
                    onClick={() => decideApproval(a.id, false)}
                  >
                    Decline
                  </button>
                </div>
              </div>
            ))}
          </div>
        </section>
      )}

      <div className="main-grid">
        <section className="panel">
          <div className="row" style={{ justifyContent: 'space-between' }}>
            <div className="label">Hybrid Command Chat</div>
            <span className={`badge ${router?.internet_online ? 'ok' : 'warn'}`}>
              {router?.internet_online ? 'ONLINE' : 'LOCAL ONLY'}
            </span>
          </div>
          <div className="chat-box">
            {messages.length === 0 && (
              <div className="hint">
                Messages route via {router?.mode.toUpperCase() || 'AUTO'} mode with privacy gate &amp;
                sticky local tools.
              </div>
            )}
            {messages.map((m, idx) => (
              <div key={idx} className={`msg ${m.role === 'user' ? 'user' : 'bot'}`}>
                {m.role === 'bot' && (
                  <div className="row" style={{ justifyContent: 'space-between', marginBottom: 4 }}>
                    <span className="badge ok">{m.backend?.toUpperCase() || 'LOCAL'}</span>
                    <button type="button" className="btn" style={{ padding: '2px 8px', fontSize: 10 }} onClick={() => speak(m.text)}>
                      Speak
                    </button>
                  </div>
                )}
                {m.text}
              </div>
            ))}
            <div ref={chatEndRef} />
          </div>
          <form onSubmit={sendMessage} className="input-row">
            <input
              type="text"
              value={input}
              onChange={(e) => setInput(e.target.value)}
              placeholder="Ask JOHN (e.g. Check my system status, Open calculator)..."
            />
            <button type="submit" className="btn active" disabled={sending || !input.trim()}>
              {sending ? '...' : 'Send'}
            </button>
          </form>
        </section>

        <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
          <section className="panel">
            <div className="row" style={{ justifyContent: 'space-between' }}>
              <div className="label">Pending knowledge.db ({pendingRag.length})</div>
              {pendingRag.length > 0 && (
                <button type="button" className="btn ok" onClick={approveAllRag}>
                  Approve All
                </button>
              )}
            </div>
            <div className="list">
              {pendingRag.length === 0 && <div className="hint">No pending articles.</div>}
              {pendingRag.map((item) => (
                <div key={item.id} className="item">
                  <div>{item.title}</div>
                  <div className="hint mono">{item.url}</div>
                </div>
              ))}
            </div>
          </section>

          <section className="panel">
            <div className="label">Latest update_status.json</div>
            <div className="hint mono" style={{ marginTop: 6 }}>
              Status: <strong>{String(updateStatus?.status || 'unknown')}</strong> • Free:{' '}
              {String(updateStatus?.free_disk_gb ?? '—')} GB
            </div>
            <div className="hint mono">Last run: {String(updateStatus?.last_run_utc || 'never')}</div>
          </section>

          <section className="panel">
            <div className="label">Recent audit.db Events</div>
            <div className="list">
              {audit.length === 0 && <div className="hint">No audit events yet.</div>}
              {audit.map((row) => (
                <div key={row.id} className="item">
                  <div className="row" style={{ justifyContent: 'space-between' }}>
                    <span className="mono">{row.tool_name}</span>
                    <span
                      className={`badge ${
                        row.outcome_status === 'ok'
                          ? 'ok'
                          : row.outcome_status === 'cancelled'
                          ? 'warn'
                          : 'err'
                      }`}
                    >
                      {row.outcome_status}
                    </span>
                  </div>
                  <div className="hint">{row.result_preview.slice(0, 120)}</div>
                </div>
              ))}
            </div>
          </section>
        </div>
      </div>
    </div>
  );
}
