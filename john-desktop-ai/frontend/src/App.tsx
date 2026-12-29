import { FormEvent, useCallback, useEffect, useState } from 'react';
import {
  Camera,
  Cpu,
  LayoutDashboard,
  ListChecks,
  OctagonX,
  RefreshCw,
  Send,
  Shield,
} from 'lucide-react';
import {
  desktopApi,
  type HealthData,
  type ModelsData,
  type SecurityStatusData,
  type SystemData,
  type TaskData,
} from './services/api';

type Tab = 'dashboard' | 'models' | 'tasks' | 'security';

export function App() {
  const [tab, setTab] = useState<Tab>('dashboard');
  const [health, setHealth] = useState<HealthData | null>(null);
  const [system, setSystem] = useState<SystemData | null>(null);
  const [models, setModels] = useState<ModelsData | null>(null);
  const [tasks, setTasks] = useState<TaskData[]>([]);
  const [security, setSecurity] = useState<SecurityStatusData | null>(null);
  const [screenPreview, setScreenPreview] = useState<string | null>(null);
  const [chatInput, setChatInput] = useState('');
  const [chatLog, setChatLog] = useState<Array<{ role: 'user' | 'assistant'; text: string }>>([]);
  const [error, setError] = useState<string | null>(null);

  const refresh = useCallback(async () => {
    setError(null);
    try {
      const [h, s, m, t, sec] = await Promise.all([
        desktopApi.health(),
        desktopApi.system(),
        desktopApi.models(),
        desktopApi.tasks(),
        desktopApi.securityStatus(),
      ]);
      setHealth(h);
      setSystem(s);
      setModels(m);
      setTasks(t.tasks);
      setSecurity(sec);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Backend unreachable on 127.0.0.1:8100');
    }
  }, []);

  useEffect(() => {
    refresh();
  }, [refresh]);

  const handleEmergencyStop = async () => {
    if (!security) return;
    try {
      await desktopApi.setEmergencyStop(!security.emergency_stop_active);
      refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to toggle emergency stop');
    }
  };

  const handleCapture = async () => {
    setError(null);
    try {
      const shot = await desktopApi.screen();
      setScreenPreview(`data:image/${shot.format};base64,${shot.image_base64}`);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Screen capture unavailable');
    }
  };

  const handleSendChat = async (e: FormEvent) => {
    e.preventDefault();
    const msg = chatInput.trim();
    if (!msg) return;
    setChatInput('');
    setChatLog((prev) => [...prev, { role: 'user', text: msg }]);
    try {
      const res = await desktopApi.chat(msg);
      setChatLog((prev) => [...prev, { role: 'assistant', text: res.response }]);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Local chat failed');
    }
  };

  const nav: Array<{ id: Tab; label: string; icon: typeof LayoutDashboard }> = [
    { id: 'dashboard', label: 'Dashboard', icon: LayoutDashboard },
    { id: 'models', label: 'Model Manager', icon: Cpu },
    { id: 'tasks', label: 'Tasks', icon: ListChecks },
    { id: 'security', label: 'Security', icon: Shield },
  ];

  return (
    <div className="flex h-screen bg-[#030712] text-slate-100">
      <aside className="flex w-60 flex-col border-r border-cyan-500/20 bg-slate-950/90 p-4">
        <div className="text-lg font-bold tracking-[0.18em] text-cyan-300">JOHN DESKTOP</div>
        <div className="mt-1 font-mono text-[10px] text-slate-400">
          Local-First Agent • v0.1.0
        </div>

        <nav className="mt-6 space-y-1">
          {nav.map(({ id, label, icon: Icon }) => (
            <button
              key={id}
              type="button"
              onClick={() => setTab(id)}
              className={`flex w-full items-center gap-2.5 rounded-lg px-3 py-2 text-xs font-medium transition ${
                tab === id
                  ? 'bg-cyan-500/20 text-cyan-200 ring-1 ring-cyan-400/35'
                  : 'text-slate-400 hover:bg-slate-800/70 hover:text-slate-100'
              }`}
            >
              <Icon className="h-4 w-4" /> {label}
            </button>
          ))}
        </nav>

        <div className="mt-auto space-y-2">
          <button
            type="button"
            onClick={handleEmergencyStop}
            className={`flex w-full items-center justify-center gap-2 rounded-lg border px-3 py-2 text-xs font-bold uppercase tracking-wider transition ${
              security?.emergency_stop_active
                ? 'border-emerald-400/50 bg-emerald-500/20 text-emerald-200'
                : 'border-rose-500/50 bg-rose-950/60 text-rose-200 hover:bg-rose-500/30'
            }`}
          >
            <OctagonX className="h-4 w-4" />
            {security?.emergency_stop_active ? 'Reset Stop' : 'Emergency Stop'}
          </button>
          <button
            type="button"
            onClick={refresh}
            className="flex w-full items-center justify-center gap-1.5 rounded-lg border border-slate-700 py-1.5 text-xs text-slate-300 hover:bg-slate-800"
          >
            <RefreshCw className="h-3.5 w-3.5" /> Refresh State
          </button>
        </div>
      </aside>

      <main className="flex flex-1 flex-col gap-4 overflow-y-auto p-6">
        {error && (
          <div className="rounded-lg border border-rose-500/40 bg-rose-950/40 px-4 py-2 text-xs text-rose-200">
            {error}
          </div>
        )}

        {tab === 'dashboard' && (
          <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
            <div className="rounded-xl border border-cyan-500/20 bg-slate-900/60 p-4">
              <div className="text-[11px] uppercase tracking-wider text-slate-400">Backend</div>
              <div className="mt-1 font-mono text-sm text-cyan-200">
                {health ? `${health.status.toUpperCase()} (${health.read_only_mode ? 'Read-Only' : 'Active'})` : 'OFFLINE'}
              </div>
              <div className="mt-2 text-xs text-slate-400">
                Ollama: {health?.ollama_reachable ? 'Connected' : 'Not reachable'}
              </div>
            </div>

            <div className="rounded-xl border border-cyan-500/20 bg-slate-900/60 p-4">
              <div className="text-[11px] uppercase tracking-wider text-slate-400">GPU &amp; VRAM</div>
              <div className="mt-1 font-mono text-sm text-cyan-200">
                {system?.system.gpu?.available
                  ? `${system.system.gpu.vram_free_mb} / ${system.system.gpu.vram_total_mb} MiB free`
                  : 'No GPU telemetry'}
              </div>
              <div className="mt-1 truncate text-xs text-slate-400">
                {system?.system.gpu?.name || system?.system.gpu?.note || '—'}
              </div>
            </div>

            <div className="rounded-xl border border-cyan-500/20 bg-slate-900/60 p-4">
              <div className="text-[11px] uppercase tracking-wider text-slate-400">Active Models</div>
              <div className="mt-1 font-mono text-xs text-cyan-200">
                Reasoning: {health?.configured_reasoning_model || '—'}
              </div>
              <div className="mt-1 font-mono text-xs text-slate-300">
                Vision: {health?.configured_vision_model || '—'}
              </div>
            </div>

            <section className="rounded-xl border border-cyan-500/20 bg-slate-900/60 p-4 lg:col-span-2">
              <h2 className="text-xs font-semibold uppercase tracking-wider text-cyan-200">
                Local AI Chat (Qwen 3 4B)
              </h2>
              <div className="mt-3 h-64 space-y-2 overflow-y-auto rounded-lg bg-slate-950/70 p-3 text-xs">
                {chatLog.length === 0 && (
                  <p className="text-slate-500">Send a prompt to test local Ollama reasoning.</p>
                )}
                {chatLog.map((m, i) => (
                  <div
                    key={i}
                    className={`rounded-lg px-3 py-2 ${
                      m.role === 'user'
                        ? 'bg-cyan-500/20 text-cyan-100'
                        : 'bg-slate-800/80 text-slate-100'
                    }`}
                  >
                    <strong className="uppercase text-[10px] text-slate-400">{m.role}: </strong>
                    {m.text}
                  </div>
                ))}
              </div>
              <form onSubmit={handleSendChat} className="mt-3 flex gap-2">
                <input
                  value={chatInput}
                  onChange={(e) => setChatInput(e.target.value)}
                  placeholder="Ask john Desktop AI..."
                  className="flex-1 rounded-lg border border-cyan-500/25 bg-slate-950 px-3 py-2 text-xs text-slate-100 outline-none focus:border-cyan-400"
                />
                <button
                  type="submit"
                  className="inline-flex items-center gap-1.5 rounded-lg bg-cyan-500 px-4 py-2 text-xs font-semibold text-slate-950 hover:bg-cyan-400"
                >
                  <Send className="h-3.5 w-3.5" /> Send
                </button>
              </form>
            </section>

            <section className="rounded-xl border border-cyan-500/20 bg-slate-900/60 p-4">
              <div className="flex items-center justify-between">
                <h2 className="text-xs font-semibold uppercase tracking-wider text-cyan-200">
                  Screen Preview
                </h2>
                <button
                  type="button"
                  onClick={handleCapture}
                  className="inline-flex items-center gap-1 rounded-md border border-cyan-500/30 px-2 py-1 text-[10px] text-cyan-200 hover:bg-cyan-500/20"
                >
                  <Camera className="h-3 w-3" /> Capture
                </button>
              </div>
              <div className="mt-3 flex h-64 items-center justify-center overflow-hidden rounded-lg border border-dashed border-cyan-500/20 bg-slate-950/70">
                {screenPreview ? (
                  <img src={screenPreview} alt="Desktop preview" className="max-h-full max-w-full object-contain" />
                ) : (
                  <span className="text-[11px] text-slate-500">On-demand capture only</span>
                )}
              </div>
            </section>
          </div>
        )}

        {tab === 'models' && (
          <div className="rounded-xl border border-cyan-500/20 bg-slate-900/60 p-5 space-y-4">
            <div className="flex items-center justify-between">
              <h2 className="text-sm font-semibold uppercase tracking-wider text-cyan-200">
                Ollama Model Manager (Sequential 6 GB VRAM)
              </h2>
              <button
                type="button"
                onClick={async () => {
                  await desktopApi.unloadModel();
                  refresh();
                }}
                className="rounded-lg border border-cyan-500/30 px-3 py-1.5 text-xs text-cyan-200 hover:bg-cyan-500/20"
              >
                Unload Active Model
              </button>
            </div>
            <div className="grid grid-cols-1 gap-3 md:grid-cols-2 text-xs">
              <div className="rounded-lg bg-slate-950/70 p-3">
                <div className="text-slate-400">Status</div>
                <div className="mt-1 font-mono text-cyan-200">
                  {models?.ollama_reachable ? `Online (v${models.ollama_version || '?'})` : 'Unreachable'}
                </div>
                {models?.error && <div className="mt-1 text-rose-300">{models.error}</div>}
              </div>
              <div className="rounded-lg bg-slate-950/70 p-3">
                <div className="text-slate-400">Currently Loaded in VRAM</div>
                <div className="mt-1 font-mono text-cyan-200">
                  {models?.active_loaded_model || 'None (lazy loaded)'}
                </div>
              </div>
            </div>
            <div className="text-xs text-slate-300">
              Installed: {models?.installed_models.length ? models.installed_models.join(', ') : 'None detected'}
            </div>
          </div>
        )}

        {tab === 'tasks' && (
          <div className="rounded-xl border border-cyan-500/20 bg-slate-900/60 p-5 space-y-3">
            <h2 className="text-sm font-semibold uppercase tracking-wider text-cyan-200">
              Tasks &amp; Approvals
            </h2>
            {tasks.length === 0 && <p className="text-xs text-slate-500">No tasks created yet.</p>}
            {tasks.map((t) => (
              <div key={t.task_id} className="rounded-lg border border-slate-800 bg-slate-950/70 p-3 text-xs">
                <div className="flex items-center justify-between gap-2">
                  <span className="font-semibold text-slate-100">{t.instruction}</span>
                  <span className="rounded bg-cyan-500/15 px-2 py-0.5 font-mono text-[10px] uppercase text-cyan-300">
                    {t.status}
                  </span>
                </div>
                <div className="mt-1 font-mono text-[10px] text-slate-500">
                  hash: {t.plan_hash.slice(0, 16)}...
                </div>
                {t.error && <div className="mt-1 text-rose-300">{t.error}</div>}
                {t.status === 'pending_approval' && (
                  <button
                    type="button"
                    onClick={async () => {
                      await desktopApi.cancelTask(t.task_id);
                      refresh();
                    }}
                    className="mt-2 rounded border border-rose-500/40 px-2 py-1 text-[10px] text-rose-200 hover:bg-rose-500/20"
                  >
                    Cancel Task
                  </button>
                )}
              </div>
            ))}
          </div>
        )}

        {tab === 'security' && (
          <div className="rounded-xl border border-cyan-500/20 bg-slate-900/60 p-5 space-y-4">
            <h2 className="text-sm font-semibold uppercase tracking-wider text-cyan-200">
              Security Policy &amp; Audit Log
            </h2>
            <div className="text-xs text-slate-300">
              Read-only mode: <strong>{security?.read_only_mode ? 'ENABLED' : 'Disabled'}</strong> •
              Emergency Stop: <strong>{security?.emergency_stop_active ? 'ACTIVE' : 'Off'}</strong>
            </div>
            <div className="space-y-1.5">
              {security?.recent_audit_events.map((ev, i) => (
                <div
                  key={i}
                  className="flex items-center justify-between rounded bg-slate-950/70 px-3 py-2 font-mono text-[11px]"
                >
                  <span className="text-cyan-200">
                    {ev.event_type}.{ev.action} <span className="text-slate-500">{ev.details}</span>
                  </span>
                  <span className={ev.status === 'success' || ev.status === 'allowed' ? 'text-emerald-300' : 'text-rose-300'}>
                    {ev.status}
                  </span>
                </div>
              ))}
            </div>
          </div>
        )}
      </main>
    </div>
  );
}

export default App;
