import { FormEvent, useCallback, useEffect, useRef, useState } from 'react';
import { BellRing, DownloadCloud, Monitor, RefreshCw, Send, Volume2, Zap } from 'lucide-react';
import { api } from '../lib/api';

interface GpuStats {
  available: boolean;
  name?: string;
  utilization_gpu_percent?: number;
  memory_used_mb?: number;
  memory_total_mb?: number;
  memory_free_mb?: number;
  memory_percent?: number;
  temperature_c?: number;
  driver_version?: string;
}

interface LoadedOllamaModel {
  name: string;
  size_mb: number;
  vram_mb: number;
  gpu_offload_percent: number;
}

interface SystemStats {
  cpu_percent: number;
  ram_percent: number;
  ram_available_gb: number;
  ram_total_gb: number;
  disk_c_free_gb: number;
  disk_c_total_gb: number;
  battery_percent: number | null;
  power_plugged: boolean | null;
  gpu?: GpuStats;
}

interface RouterInfo {
  mode: 'auto' | 'offline' | 'online';
  local_model: string;
  cloud_provider: string;
  cloud_model: string;
  cloud_key_configured: boolean;
  internet_online: boolean;
}

interface ChatEntry {
  role: 'user' | 'bot';
  text: string;
  backend?: string;
}

export function PcAgentView() {
  const [system, setSystem] = useState<SystemStats | null>(null);
  const [router, setRouter] = useState<RouterInfo | null>(null);
  const [updateStatus, setUpdateStatus] = useState<Record<string, unknown> | null>(null);
  const [audit, setAudit] = useState<Array<Record<string, unknown>>>([]);
  const [pendingRag, setPendingRag] = useState<
    Array<{ id: number; title: string; url: string; fetched_at: string }>
  >([]);
  const [approvals, setApprovals] = useState<Array<{ id: string; prompt: string }>>([]);
  const [messages, setMessages] = useState<ChatEntry[]>([]);
  const [input, setInput] = useState('');
  const [sending, setSending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [wsState, setWsState] = useState<'connecting' | 'live' | 'offline'>('connecting');
  const [ollamaOnline, setOllamaOnline] = useState<boolean | null>(null);
  const [loadedModels, setLoadedModels] = useState<LoadedOllamaModel[]>([]);
  const [startingGpu, setStartingGpu] = useState(false);
  const [includeWebUpdate, setIncludeWebUpdate] = useState(true);
  const [updating, setUpdating] = useState(false);
  const [autoUpdate, setAutoUpdate] = useState<{
    exists: boolean;
    enabled: boolean;
    state: string;
    next_run: string | null;
  } | null>(null);
  const [togglingAuto, setTogglingAuto] = useState(false);
  const chatEndRef = useRef<HTMLDivElement | null>(null);

  const loadAll = useCallback(async () => {
    try {
      const [st, a, r, g, sch] = await Promise.all([
        api.pcStatus(),
        api.pcAudit(20),
        api.pcPendingKnowledge(),
        api.pcGpu().catch(() => null),
        api.pcUpdateSchedule().catch(() => null),
      ]);
      setSystem(st.system as SystemStats);
      setRouter(st.router as RouterInfo);
      const upd = st.update_status as Record<string, unknown>;
      setUpdateStatus(upd);
      setUpdating(Boolean(upd?.running));
      if (g) {
        setOllamaOnline(g.ollama_online);
        setLoadedModels(g.loaded_models);
      }
      if (sch) setAutoUpdate(sch);
      setApprovals((st.pending_approvals as Array<{ id: string; prompt: string }>) || []);
      setAudit(a);
      setPendingRag(r);
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'JOHN PC bridge (127.0.0.1:8787) unreachable.');
    }
  }, []);

  useEffect(() => {
    loadAll();
    const fallbackTimer = window.setInterval(() => {
      if (wsState !== 'live') {
        loadAll();
      }
    }, 10000);
    return () => window.clearInterval(fallbackTimer);
  }, [loadAll, wsState]);

  useEffect(() => {
    let cancelled = false;
    let socket: WebSocket | null = null;
    let reconnectTimer: number | null = null;
    let attempt = 0;

    const connect = () => {
      if (cancelled) return;
      const wsUrl = api.getPcWebSocketUrl();
      if (!wsUrl) {
        setWsState('offline');
        return;
      }

      setWsState('connecting');
      socket = new WebSocket(wsUrl);

      socket.onopen = () => {
        if (cancelled) return;
        attempt = 0;
        setWsState('live');
      };

      socket.onmessage = (evt) => {
        if (cancelled) return;
        try {
          const data = JSON.parse(evt.data) as Record<string, unknown>;
          const type = String(data.type ?? '');

          if (type === 'bridge_status') {
            setWsState(data.connected ? 'live' : 'offline');
            if (!data.connected && data.detail) {
              setError(String(data.detail));
            }
          } else if (type === 'telemetry') {
            if (data.system) setSystem(data.system as SystemStats);
            if (data.mode) {
              setRouter((prev) =>
                prev ? { ...prev, mode: data.mode as RouterInfo['mode'] } : prev
              );
            }
            setError(null);
          } else if (type === 'mode_changed' && data.mode) {
            setRouter((prev) =>
              prev ? { ...prev, mode: data.mode as RouterInfo['mode'] } : prev
            );
          } else if (type === 'approval_requested' && data.approval) {
            const incoming = data.approval as { id: string; prompt: string };
            setApprovals((prev) =>
              prev.some((a) => a.id === incoming.id) ? prev : [...prev, incoming]
            );
          } else if (type === 'approval_resolved' && data.id) {
            const resolvedId = String(data.id);
            setApprovals((prev) => prev.filter((a) => a.id !== resolvedId));
          } else if (type === 'chat_reply' && Array.isArray(data.audit)) {
            setAudit(data.audit as Array<Record<string, unknown>>);
          } else if (type === 'knowledge_updated') {
            api.pcPendingKnowledge().then(setPendingRag).catch(() => {});
          } else if (type === 'update_started') {
            setUpdating(true);
          } else if (type === 'update_finished' && data.update_status) {
            setUpdating(false);
            setUpdateStatus(data.update_status as Record<string, unknown>);
            api.pcPendingKnowledge().then(setPendingRag).catch(() => {});
          } else if (type === 'ollama_status') {
            setOllamaOnline(Boolean(data.ollama_online));
            if (Array.isArray(data.loaded_models)) {
              setLoadedModels(data.loaded_models as LoadedOllamaModel[]);
            }
          } else if (type === 'auto_update_changed' && data.schedule) {
            setAutoUpdate(
              data.schedule as {
                exists: boolean;
                enabled: boolean;
                state: string;
                next_run: string | null;
              }
            );
          }
        } catch {
          // Ignore malformed WS frames
        }
      };

      socket.onclose = () => {
        if (cancelled) return;
        setWsState('offline');
        const delay = Math.min(2000 * Math.pow(2, attempt), 15000);
        attempt += 1;
        reconnectTimer = window.setTimeout(connect, delay);
      };

      socket.onerror = () => {
        socket?.close();
      };
    };

    connect();

    return () => {
      cancelled = true;
      if (reconnectTimer !== null) window.clearTimeout(reconnectTimer);
      socket?.close();
    };
  }, []);

  useEffect(() => {
    chatEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages]);

  const switchMode = async (mode: 'auto' | 'offline' | 'online') => {
    try {
      await api.pcSetMode(mode);
      setRouter((prev) => (prev ? { ...prev, mode } : prev));
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to switch mode.');
    }
  };

  const handleSend = async (e: FormEvent) => {
    e.preventDefault();
    const text = input.trim();
    if (!text || sending) return;
    setInput('');
    setSending(true);
    setMessages((prev) => [...prev, { role: 'user', text }]);
    try {
      const res = await api.pcChat(text);
      setMessages((prev) => [...prev, { role: 'bot', text: res.reply, backend: res.backend }]);
      if (Array.isArray(res.audit)) setAudit(res.audit);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'PC Agent chat failed.');
    } finally {
      setSending(false);
    }
  };

  const decideApproval = async (id: string, approved: boolean) => {
    try {
      await api.pcDecideApproval(id, approved);
      setApprovals((prev) => prev.filter((a) => a.id !== id));
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Approval action failed.');
    }
  };

  const approveAllRag = async () => {
    try {
      await api.pcApproveAllKnowledge();
      loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to approve pending knowledge.');
    }
  };

  const handleStartGpu = async () => {
    setStartingGpu(true);
    setError(null);
    try {
      const res = await api.pcStartOllama();
      setOllamaOnline(res.ollama_online);
      setLoadedModels(res.loaded_models);
      if (!res.ollama_online) {
        setError('Could not start Ollama GPU daemon.');
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to start Ollama GPU.');
    } finally {
      setStartingGpu(false);
    }
  };

  const handleGetUpdate = async () => {
    setUpdating(true);
    setError(null);
    try {
      const res = await api.pcRunUpdate(includeWebUpdate);
      setUpdateStatus(res.update_status);
      if (!res.started && !res.already_running) {
        setUpdating(false);
      }
    } catch (err) {
      setUpdating(false);
      setError(err instanceof Error ? err.message : 'Failed to trigger update.');
    }
  };

  const handleToggleAutoUpdate = async () => {
    if (!autoUpdate || togglingAuto) return;
    setTogglingAuto(true);
    setError(null);
    try {
      const next = await api.pcSetUpdateSchedule(!autoUpdate.enabled);
      setAutoUpdate(next);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to update schedule.');
    } finally {
      setTogglingAuto(false);
    }
  };

  return (
    <div className="flex h-full flex-col gap-3 overflow-y-auto pr-1">
      {/* Top Toolbar */}
      <div className="glass-panel flex flex-wrap items-center justify-between gap-2 rounded-2xl px-4 py-3">
        <div className="flex items-center gap-2">
          <Monitor className="h-4 w-4 text-cyan-300" />
          <span className="text-xs font-semibold tracking-tight text-white">
            Local Dell G15 PC Agent
          </span>
          <span
            className={`rounded-full border px-2 py-0.5 font-mono text-[10px] uppercase ${
              router
                ? 'border-emerald-400/40 bg-emerald-500/15 text-emerald-300'
                : 'border-rose-400/40 bg-rose-950/40 text-rose-300'
            }`}
          >
            {router ? `BRIDGE ONLINE • ${router.local_model}` : 'BRIDGE OFFLINE'}
          </span>
          <span
            className={`inline-flex items-center gap-1.5 rounded-full border px-2 py-0.5 font-mono text-[10px] uppercase ${
              wsState === 'live'
                ? 'border-cyan-400/40 bg-cyan-500/15 text-cyan-200'
                : wsState === 'connecting'
                ? 'border-amber-400/40 bg-amber-500/15 text-amber-200'
                : 'border-slate-600/60 bg-slate-900/70 text-slate-400'
            }`}
            title="Live WebSocket stream relayed via /api/v1/pc/ws"
          >
            <span
              className={`h-1.5 w-1.5 rounded-full ${
                wsState === 'live'
                  ? 'animate-pulse bg-cyan-300'
                  : wsState === 'connecting'
                  ? 'bg-amber-300'
                  : 'bg-slate-500'
              }`}
            />
            {wsState === 'live' ? 'WS LIVE' : wsState === 'connecting' ? 'WS...' : 'POLLING'}
          </span>
        </div>

        <div className="flex items-center gap-1.5">
          <button
            type="button"
            onClick={handleStartGpu}
            disabled={startingGpu}
            className={`inline-flex items-center gap-1 rounded-lg border px-2.5 py-1 font-mono text-[10px] font-semibold uppercase tracking-wider transition disabled:opacity-50 ${
              ollamaOnline
                ? 'border-emerald-400/40 bg-emerald-500/15 text-emerald-200'
                : 'border-amber-400/40 bg-amber-500/15 text-amber-200 hover:bg-amber-500/25'
            }`}
            title="Start or check local Ollama CUDA GPU runtime"
          >
            <Zap className="h-3 w-3" />
            {startingGpu ? 'Starting...' : ollamaOnline ? 'GPU READY' : 'START GPU'}
          </button>
          {(['auto', 'offline', 'online'] as const).map((m) => (
            <button
              key={m}
              type="button"
              onClick={() => switchMode(m)}
            className={`rounded-lg px-2.5 py-1 font-mono text-[10px] font-medium uppercase tracking-wider transition ${
              router?.mode === m
                ? 'bg-sky-500 text-slate-950'
                : 'border border-slate-700/80 bg-slate-900/70 text-slate-300 hover:border-slate-500'
            }`}
            >
              {m}
            </button>
          ))}
          <button
            type="button"
            onClick={loadAll}
            className="rounded-lg border border-slate-700/80 p-1.5 text-cyan-300 hover:bg-cyan-500/15"
            title="Refresh"
          >
            <RefreshCw className="h-3.5 w-3.5" />
          </button>
        </div>
      </div>

      {error && (
        <div className="rounded-xl border border-rose-500/40 bg-rose-950/40 px-4 py-2.5 text-xs text-rose-200">
          {error}
        </div>
      )}

      {/* Telemetry Row */}
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-5">
        <div className="glass-panel rounded-2xl p-3.5">
          <div className="font-mono text-[10px] uppercase tracking-wider text-slate-400">CPU</div>
          <div className="mt-1 font-mono text-xl font-semibold tabular-nums text-white">
            {system ? `${system.cpu_percent}%` : '—'}
          </div>
          <div className="text-[10px] text-slate-500">i5-13450HX (1s sample)</div>
        </div>
        <div className="glass-panel rounded-2xl p-3.5">
          <div className="font-mono text-[10px] uppercase tracking-wider text-slate-400">RAM</div>
          <div className="mt-1 font-mono text-xl font-semibold tabular-nums text-white">
            {system ? `${system.ram_percent}%` : '—'}
          </div>
          <div className="text-[10px] text-slate-500">
            {system ? `${system.ram_available_gb} / ${system.ram_total_gb} GB free` : ''}
          </div>
        </div>
        <div className="glass-panel rounded-2xl p-3.5">
          <div className="flex items-center justify-between font-mono text-[10px] uppercase tracking-wider text-slate-400">
            <span>GPU (CUDA)</span>
            {system?.gpu?.temperature_c !== undefined && (
              <span className="text-emerald-300">{system.gpu.temperature_c}°C</span>
            )}
          </div>
          <div className="mt-1 font-mono text-xl font-semibold tabular-nums text-white">
            {system?.gpu?.available ? `${system.gpu.utilization_gpu_percent}%` : 'N/A'}
          </div>
          <div className="truncate text-[10px] text-slate-500">
            {system?.gpu?.available
              ? `${system.gpu.memory_used_mb} / ${system.gpu.memory_total_mb} MiB VRAM`
              : 'No NVIDIA GPU detected'}
          </div>
          {loadedModels.length > 0 && (
            <div className="mt-0.5 truncate font-mono text-[9px] text-emerald-300">
              {loadedModels[0].name}: {loadedModels[0].gpu_offload_percent}% GPU
            </div>
          )}
        </div>
        <div className="glass-panel rounded-2xl p-3.5">
          <div className="font-mono text-[10px] uppercase tracking-wider text-slate-400">
            Disk C:\ Free
          </div>
          <div className="mt-1 font-mono text-xl font-semibold tabular-nums text-white">
            {system ? `${system.disk_c_free_gb} GB` : '—'}
          </div>
          <div className="text-[10px] text-slate-500">
            {system ? `of ${system.disk_c_total_gb} GB total` : ''}
          </div>
        </div>
        <div className="glass-panel rounded-2xl p-3.5">
          <div className="font-mono text-[10px] uppercase tracking-wider text-slate-400">
            Battery
          </div>
          <div className="mt-1 font-mono text-xl font-semibold tabular-nums text-white">
            {system && system.battery_percent !== null ? `${system.battery_percent}%` : 'AC'}
          </div>
          <div className="text-[10px] text-slate-500">
            {system?.power_plugged ? 'Plugged in' : 'On battery'}
          </div>
        </div>
      </div>

      {/* Pending Approvals Banner */}
      {approvals.length > 0 && (
        <div className="rounded-2xl border border-amber-400/50 bg-amber-950/30 p-4">
          <div className="font-mono text-[11px] font-semibold uppercase tracking-wider text-amber-300">
            Pending Human Approval ({approvals.length})
          </div>
          <div className="mt-2 space-y-2">
            {approvals.map((a) => (
              <div
                key={a.id}
                className="flex flex-wrap items-center justify-between gap-2 rounded-lg bg-slate-900/80 px-3 py-2 text-xs text-slate-100"
              >
                <span>{a.prompt}</span>
                <div className="flex gap-2">
                  <button
                    type="button"
                    onClick={() => decideApproval(a.id, true)}
                    className="rounded-md bg-emerald-500/20 px-3 py-1 text-[11px] font-semibold text-emerald-200 ring-1 ring-emerald-400/40 hover:bg-emerald-500/30"
                  >
                    Approve
                  </button>
                  <button
                    type="button"
                    onClick={() => decideApproval(a.id, false)}
                    className="rounded-md bg-rose-500/20 px-3 py-1 text-[11px] font-semibold text-rose-200 ring-1 ring-rose-400/40 hover:bg-rose-500/30"
                  >
                    Decline
                  </button>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Main Split */}
      <div className="grid min-h-0 flex-1 grid-cols-1 gap-3 lg:grid-cols-12">
        {/* Hybrid Ollama/Gemini Chat */}
        <section className="glass-panel flex min-h-[300px] flex-col rounded-2xl p-4 lg:col-span-7">
          <div className="mb-2 flex items-center justify-between">
            <span className="font-mono text-[11px] uppercase tracking-wider text-slate-400">
              Hybrid PC Chat (Privacy Gate + Kokoro TTS)
            </span>
            <span
              className={`rounded-full px-2 py-0.5 font-mono text-[10px] uppercase ${
                router?.internet_online
                  ? 'bg-emerald-500/15 text-emerald-300'
                  : 'bg-amber-500/15 text-amber-300'
              }`}
            >
              {router?.internet_online ? 'ONLINE' : 'LOCAL ONLY'}
            </span>
          </div>

          <div className="min-h-0 flex-1 space-y-2.5 overflow-y-auto pr-1">
            {messages.length === 0 && (
              <p className="py-6 text-center text-xs text-slate-400">
                Ask JOHN to inspect live CPU/RAM, list top tasks, launch an allow-listed app, or
                search approved `knowledge.db` articles.
              </p>
            )}
            {messages.map((m, i) => (
              <div
                key={i}
                className={`flex ${m.role === 'user' ? 'justify-end' : 'justify-start'}`}
              >
                <div
                  className={`max-w-[88%] rounded-xl px-3.5 py-2.5 text-xs leading-relaxed whitespace-pre-wrap ${
                    m.role === 'user'
                      ? 'bg-cyan-500/20 text-cyan-50 ring-1 ring-cyan-400/35'
                      : 'border border-slate-800/80 bg-slate-900/85 text-slate-100'
                  }`}
                >
                  {m.role === 'bot' && (
                    <div className="mb-1 flex items-center justify-between gap-4 font-mono text-[10px]">
                      <span className="text-emerald-300 uppercase">{m.backend || 'local'}</span>
                      <button
                        type="button"
                        onClick={() => api.pcSpeak(m.text).catch(() => {})}
                        className="inline-flex items-center gap-1 text-cyan-300 hover:text-cyan-100"
                      >
                        <Volume2 className="h-3 w-3" /> Speak (Kokoro)
                      </button>
                    </div>
                  )}
                  {m.text}
                </div>
              </div>
            ))}
            <div ref={chatEndRef} />
          </div>

          <form onSubmit={handleSend} className="mt-3 flex items-center gap-2">
            <input
              value={input}
              onChange={(e) => setInput(e.target.value)}
              placeholder="Check my system status, Open calculator, or ask anything..."
              className="h-10 flex-1 rounded-xl border border-slate-700/80 bg-slate-900/85 px-3.5 text-xs text-slate-100 placeholder-slate-500 outline-none focus:border-sky-500"
            />
            <button
              type="submit"
              disabled={sending || !input.trim()}
              className="inline-flex h-10 items-center gap-1.5 rounded-xl bg-sky-500 px-4 text-xs font-semibold text-slate-950 transition hover:bg-sky-400 disabled:opacity-40"
            >
              <Send className="h-3.5 w-3.5" /> {sending ? '…' : 'Send'}
            </button>
          </form>
        </section>

        {/* Right Side: RAG + Updater + Audit */}
        <section className="flex flex-col gap-3 lg:col-span-5">
          <div className="glass-panel rounded-2xl p-4">
            <div className="flex items-center justify-between">
              <span className="font-mono text-[11px] uppercase tracking-wider text-slate-400">
                Pending knowledge.db ({pendingRag.length})
              </span>
              {pendingRag.length > 0 && (
                <button
                  type="button"
                  onClick={approveAllRag}
                  className="rounded-md bg-emerald-500/20 px-2.5 py-0.5 text-[10px] font-semibold text-emerald-200 ring-1 ring-emerald-400/40 hover:bg-emerald-500/30"
                >
                  Approve All
                </button>
              )}
            </div>
            <div className="mt-2 max-h-24 space-y-1.5 overflow-y-auto text-[11px]">
              {pendingRag.length === 0 && (
                <p className="text-slate-500">No pending articles awaiting review.</p>
              )}
              {pendingRag.map((item) => (
                <div key={item.id} className="rounded-lg bg-slate-900/65 px-2.5 py-1.5">
                  <div className="text-slate-200">{item.title}</div>
                  <div className="truncate font-mono text-[10px] text-slate-500">{item.url}</div>
                </div>
              ))}
            </div>
          </div>

          <div className="glass-panel rounded-2xl p-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="font-mono text-[11px] uppercase tracking-wider text-slate-400">
                JohnAutoUpdater (Get Update)
              </div>
              <div className="flex items-center gap-2">
                <label className="flex cursor-pointer items-center gap-1 font-mono text-[10px] text-slate-400">
                  <input
                    type="checkbox"
                    checked={includeWebUpdate}
                    onChange={(e) => setIncludeWebUpdate(e.target.checked)}
                    className="accent-sky-400"
                  />
                  Web RAG
                </label>
                <button
                  type="button"
                  onClick={handleGetUpdate}
                  disabled={updating}
                  className="inline-flex items-center gap-1 rounded-lg bg-cyan-500/20 px-2.5 py-1 font-mono text-[10px] font-semibold uppercase text-cyan-200 ring-1 ring-cyan-400/40 hover:bg-cyan-500/30 disabled:opacity-50"
                >
                  <DownloadCloud className={`h-3.5 w-3.5 ${updating ? 'animate-pulse' : ''}`} />
                  {updating ? 'Updating...' : 'Get Update'}
                </button>
              </div>
            </div>
            <div className="mt-1.5 font-mono text-[11px] text-cyan-200">
              Status: {updating ? 'running' : String(updateStatus?.status ?? 'unknown')} • Free:{' '}
              {String(updateStatus?.free_disk_gb ?? '—')} GB
            </div>
            <div className="truncate font-mono text-[10px] text-slate-500">
              Last run: {String(updateStatus?.last_run_utc ?? 'never')}
              {Array.isArray(updateStatus?.outdated_python_packages)
                ? ` • ${updateStatus.outdated_python_packages.length} outdated pip pkg(s)`
                : ''}
            </div>
            <div className="mt-2.5 flex flex-wrap items-center justify-between gap-2 border-t border-slate-800/80 pt-2">
              <div className="font-mono text-[10px] text-slate-400">
                Auto-Update:{' '}
                <span className={autoUpdate?.enabled ? 'text-emerald-300' : 'text-amber-300'}>
                  {autoUpdate ? `${autoUpdate.enabled ? 'ON' : 'OFF'} (${autoUpdate.state})` : '—'}
                </span>
                {autoUpdate?.next_run && (
                  <span className="ml-1.5 text-slate-500">
                    · Next {new Date(autoUpdate.next_run).toLocaleDateString()} 03:00
                  </span>
                )}
              </div>
              {autoUpdate?.exists && (
                <button
                  type="button"
                  disabled={togglingAuto}
                  onClick={handleToggleAutoUpdate}
                  className={`rounded-md border px-2 py-0.5 font-mono text-[10px] font-medium transition disabled:opacity-50 ${
                    autoUpdate.enabled
                      ? 'border-emerald-500/40 bg-emerald-500/15 text-emerald-200 hover:bg-emerald-500/25'
                      : 'border-slate-700 bg-slate-900 text-slate-300 hover:bg-slate-800'
                  }`}
                >
                  {togglingAuto ? '…' : autoUpdate.enabled ? 'Auto: ON' : 'Auto: OFF'}
                </button>
              )}
            </div>
          </div>

          <div className="glass-panel flex min-h-0 flex-1 flex-col rounded-2xl p-4">
            <div className="font-mono text-[11px] uppercase tracking-wider text-slate-400">
              Recent audit.db Events
            </div>
            <div className="mt-2 max-h-48 space-y-1.5 overflow-y-auto pr-1 text-[11px]">
              {audit.length === 0 && <p className="text-slate-500">No audit events recorded yet.</p>}
              {audit.map((row) => (
                <div
                  key={String(row.id)}
                  className="rounded-lg border border-slate-800 bg-slate-900/65 px-2.5 py-1.5"
                >
                  <div className="flex items-center justify-between gap-2 font-mono">
                    <span className="text-cyan-200">{String(row.tool_name)}</span>
                    <span
                      className={`rounded px-1.5 py-0.5 text-[9px] uppercase ${
                        row.outcome_status === 'ok'
                          ? 'bg-emerald-500/15 text-emerald-300'
                          : row.outcome_status === 'cancelled'
                          ? 'bg-amber-500/15 text-amber-300'
                          : 'bg-rose-500/15 text-rose-300'
                      }`}
                    >
                      {String(row.outcome_status)}
                    </span>
                  </div>
                  <div className="mt-0.5 truncate text-[10px] text-slate-400">
                    {String(row.result_preview ?? '')}
                  </div>
                </div>
              ))}
            </div>
          </div>
        </section>
      </div>

      {/* Floating Instant Approval Popup Toast */}
      {approvals.length > 0 && (
        <div className="fixed right-5 bottom-5 z-50 w-full max-w-sm rounded-2xl border border-amber-400/60 bg-slate-950/95 p-4 shadow-2xl shadow-amber-950/50 backdrop-blur-md">
          <div className="flex items-center gap-2 font-mono text-[11px] font-semibold uppercase tracking-wider text-amber-300">
            <BellRing className="h-4 w-4 animate-pulse" />
            Action Approval Required ({approvals.length})
          </div>
          <p className="mt-2 rounded-lg bg-slate-900/90 px-3 py-2 text-xs text-slate-100">
            {approvals[0].prompt}
          </p>
          <div className="mt-3 flex justify-end gap-2">
            <button
              type="button"
              onClick={() => decideApproval(approvals[0].id, false)}
              className="rounded-lg bg-rose-500/20 px-3.5 py-1.5 text-xs font-semibold text-rose-200 ring-1 ring-rose-400/40 hover:bg-rose-500/30"
            >
              Decline
            </button>
            <button
              type="button"
              onClick={() => decideApproval(approvals[0].id, true)}
              className="rounded-lg bg-emerald-500/25 px-3.5 py-1.5 text-xs font-semibold text-emerald-200 ring-1 ring-emerald-400/50 hover:bg-emerald-500/35"
            >
              Approve
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
