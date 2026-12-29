import { FormEvent, useCallback, useEffect, useState } from 'react';
import {
  Activity,
  Bot,
  Brain,
  CheckSquare,
  Globe,
  GraduationCap,
  Languages,
  OctagonX,
  Pause,
  Play,
  RefreshCw,
  Send,
  Shield,
  Trash2,
} from 'lucide-react';
import {
  brainApi,
  type AgentInfo,
  type AgentRun,
  type BrainStatus,
  type KnowledgeDoc,
  type KnowledgeGap,
  type LanguageCode,
  type ModelVersion,
  type OrchestrateResult,
  type TrainingDataset,
  type UpdateHistoryItem,
  type UpdateSummary,
} from './services/api';

type Tab = 'brain' | 'agents' | 'language' | 'research' | 'training' | 'security';

export function App() {
  const [tab, setTab] = useState<Tab>('brain');
  const [status, setStatus] = useState<BrainStatus | null>(null);
  const [agents, setAgents] = useState<AgentInfo[]>([]);
  const [runs, setRuns] = useState<AgentRun[]>([]);
  const [docs, setDocs] = useState<KnowledgeDoc[]>([]);
  const [updateHistory, setUpdateHistory] = useState<UpdateHistoryItem[]>([]);
  const [dailySummary, setDailySummary] = useState<UpdateSummary | null>(null);
  const [gaps, setGaps] = useState<KnowledgeGap[]>([]);
  const [datasets, setDatasets] = useState<TrainingDataset[]>([]);
  const [models, setModels] = useState<ModelVersion[]>([]);
  const [qlora, setQlora] = useState<Record<string, unknown> | null>(null);
  const [terms, setTerms] = useState<Array<{ id: string; term: string; translation: string; source_lang: string; target_lang: string }>>([]);
  const [corrections, setCorrections] = useState<Array<{ id: string; language: string; original_text: string; corrected_text: string }>>([]);
  const [approvals, setApprovals] = useState<Array<{ id: string; task_id: string; plan_hash: string }>>([]);
  const [auditEvents, setAuditEvents] = useState<Array<{ id: string; event_type: string; action: string; status: string; details: string }>>([]);

  const [prompt, setPrompt] = useState('');
  const [privacyMode, setPrivacyMode] = useState<'local_only' | 'cloud_allowed'>('local_only');
  const [orchResult, setOrchResult] = useState<OrchestrateResult | null>(null);
  const [langText, setLangText] = useState('');
  const [langDetected, setLangDetected] = useState<string | null>(null);
  const [newTerm, setNewTerm] = useState('');
  const [newTrans, setNewTrans] = useState('');
  const [origCorr, setOrigCorr] = useState('');
  const [fixedCorr, setFixedCorr] = useState('');
  const [refreshUrl, setRefreshUrl] = useState('https://docs.python.org/3/');
  const [schedInput, setSchedInput] = useState('');
  const [dsName, setDsName] = useState('');
  const [error, setError] = useState<string | null>(null);

  const loadAll = useCallback(async () => {
    setError(null);
    try {
      const [st, ag, ar, kd, uh, us, gp, ds, mv, tm, cr, ap, au] = await Promise.all([
        brainApi.status(),
        brainApi.agents(),
        brainApi.agentRuns(),
        brainApi.documents(),
        brainApi.updatesHistory(),
        brainApi.updatesSummary('daily'),
        brainApi.gaps(),
        brainApi.datasets(),
        brainApi.models(),
        brainApi.terms(),
        brainApi.corrections(),
        brainApi.approvals(),
        brainApi.audit(),
      ]);
      setStatus(st);
      setAgents(ag.agents);
      setRuns(ar.runs);
      setDocs(kd.documents);
      setUpdateHistory(uh.updates);
      setDailySummary(us);
      setGaps(gp.gaps);
      setDatasets(ds.datasets);
      setModels(mv.models);
      setTerms(tm.terms);
      setCorrections(cr.corrections);
      setApprovals(ap.approvals);
      setAuditEvents(au.events);
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Brain 2.0 backend offline (127.0.0.1:8200)');
    }
  }, []);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  const handleOrchestrate = async (e: FormEvent) => {
    e.preventDefault();
    if (!prompt.trim()) return;
    setError(null);
    try {
      const res = await brainApi.orchestrate(prompt.trim(), privacyMode);
      setOrchResult(res);
      setPrompt('');
      loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Orchestration failed.');
    }
  };

  const handleLangChange = async (lang: LanguageCode) => {
    try {
      await brainApi.setLanguagePref(lang);
      loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not update language preference.');
    }
  };

  const nav: Array<{ id: Tab; label: string; icon: typeof Brain }> = [
    { id: 'brain', label: 'Master Brain', icon: Brain },
    { id: 'agents', label: 'Agents (11)', icon: Bot },
    { id: 'language', label: 'Telugu / English', icon: Languages },
    { id: 'research', label: 'Research & Updates', icon: Globe },
    { id: 'training', label: 'Learning & Training', icon: GraduationCap },
    { id: 'security', label: 'Security & Approvals', icon: Shield },
  ];

  return (
    <div className="flex h-screen bg-[#040914] text-slate-100">
      <aside className="flex w-64 shrink-0 flex-col border-r border-cyan-500/20 bg-slate-950/95 p-4">
        <div className="text-sm font-bold tracking-[0.2em] text-cyan-300">JOHN BRAIN 2.0</div>
        <div className="mt-1 font-mono text-[10px] text-slate-400">
          {status ? `v${status.version} • ${status.status.toUpperCase()}` : 'OFFLINE'}
        </div>

        <nav className="mt-5 space-y-1">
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

        <div className="mt-5 rounded-lg border border-cyan-500/15 bg-slate-900/60 p-3">
          <div className="mb-1.5 font-mono text-[10px] uppercase text-slate-400">Language</div>
          <select
            value={status?.preferred_language ?? 'en'}
            onChange={(e) => handleLangChange(e.target.value as LanguageCode)}
            className="w-full rounded border border-cyan-500/25 bg-slate-950 px-2 py-1.5 text-xs text-cyan-200 outline-none"
          >
            <option value="en">English (en)</option>
            <option value="te">Telugu — తెలుగు (te)</option>
            <option value="te-en">Telugu + English (te-en)</option>
            <option value="te-roman">Roman Telugu (te-roman)</option>
          </select>
          <div className="mt-3 mb-1.5 font-mono text-[10px] uppercase text-slate-400">Privacy Mode</div>
          <button
            type="button"
            onClick={() => setPrivacyMode((m) => (m === 'local_only' ? 'cloud_allowed' : 'local_only'))}
            className={`w-full rounded border px-2 py-1.5 font-mono text-[10px] font-semibold uppercase transition ${
              privacyMode === 'cloud_allowed'
                ? 'border-amber-400/50 bg-amber-500/15 text-amber-200'
                : 'border-emerald-400/40 bg-emerald-500/15 text-emerald-200'
            }`}
          >
            {privacyMode === 'cloud_allowed' ? 'Cloud Allowed (Hybrid)' : 'Local Only (Private)'}
          </button>
        </div>

        <div className="mt-auto space-y-2">
          <button
            type="button"
            onClick={() => brainApi.setStop(!status?.emergency_stop_active).then(loadAll)}
            className={`flex w-full items-center justify-center gap-1.5 rounded-lg border py-2 text-xs font-bold uppercase tracking-wider ${
              status?.emergency_stop_active
                ? 'border-emerald-400/50 bg-emerald-500/20 text-emerald-200'
                : 'border-rose-500/50 bg-rose-950/60 text-rose-200'
            }`}
          >
            <OctagonX className="h-3.5 w-3.5" />
            {status?.emergency_stop_active ? 'Reset Stop' : 'Emergency Stop'}
          </button>
          <button
            type="button"
            onClick={loadAll}
            className="flex w-full items-center justify-center gap-1.5 rounded-lg border border-slate-700 py-1.5 text-xs text-slate-300 hover:bg-slate-800"
          >
            <RefreshCw className="h-3.5 w-3.5" /> Refresh State
          </button>
        </div>
      </aside>

      <main className="flex-1 overflow-y-auto p-6 space-y-4">
        {error && (
          <div className="rounded-lg border border-rose-500/40 bg-rose-950/40 px-4 py-2 text-xs text-rose-200">
            {error}
          </div>
        )}

        {tab === 'brain' && (
          <div className="space-y-4">
            <div className="grid grid-cols-2 gap-3 lg:grid-cols-4 text-xs">
              <div className="rounded-xl border border-cyan-500/20 bg-slate-900/60 p-4">
                <div className="text-[10px] uppercase text-slate-400">Agents Ready</div>
                <div className="mt-1 font-mono text-lg text-cyan-200">{status?.registered_agents ?? '—'}</div>
              </div>
              <div className="rounded-xl border border-cyan-500/20 bg-slate-900/60 p-4">
                <div className="text-[10px] uppercase text-slate-400">Knowledge Base</div>
                <div className="mt-1 font-mono text-lg text-cyan-200">
                  {status ? `${status.knowledge.documents} docs / ${status.knowledge.chunks} ch` : '—'}
                </div>
              </div>
              <div className="rounded-xl border border-cyan-500/20 bg-slate-900/60 p-4">
                <div className="text-[10px] uppercase text-slate-400">Approved Memories</div>
                <div className="mt-1 font-mono text-lg text-cyan-200">{status?.approved_memories ?? '—'}</div>
              </div>
              <div className="rounded-xl border border-cyan-500/20 bg-slate-900/60 p-4">
                <div className="text-[10px] uppercase text-slate-400">Live Weight Training</div>
                <div className="mt-1 font-mono text-sm text-amber-300">
                  {status?.training.deployed_model || 'Inactive (Offline QLoRA Only)'}
                </div>
              </div>
            </div>

            {status?.cloud_providers && (
              <div className="flex flex-wrap items-center gap-2 text-[11px]">
                <span className="font-mono uppercase text-slate-400">Cloud Adapters:</span>
                {status.cloud_providers.map((cp) => (
                  <span
                    key={cp.id}
                    className={`rounded-full border px-2.5 py-0.5 font-mono ${
                      cp.configured && cp.active_enabled
                        ? 'border-emerald-500/40 bg-emerald-500/15 text-emerald-200'
                        : cp.configured
                        ? 'border-amber-500/35 bg-amber-500/10 text-amber-200'
                        : 'border-slate-700 bg-slate-900 text-slate-400'
                    }`}
                  >
                    {cp.id}: {cp.configured ? (cp.active_enabled ? 'active' : 'key ready (cloud off)') : 'no key'}
                  </span>
                ))}
              </div>
            )}

            <form onSubmit={handleOrchestrate} className="flex gap-2">
              <input
                value={prompt}
                onChange={(e) => setPrompt(e.target.value)}
                placeholder="Ask Master Brain in English, తెలుగు, or Roman Telugu..."
                className="flex-1 rounded-xl border border-cyan-500/25 bg-slate-950 px-4 py-2.5 text-sm outline-none focus:border-cyan-400"
              />
              <button
                type="submit"
                className="inline-flex items-center gap-1.5 rounded-xl bg-cyan-500 px-5 py-2.5 text-sm font-semibold text-slate-950 hover:bg-cyan-400"
              >
                <Send className="h-4 w-4" /> Orchestrate
              </button>
            </form>

            {orchResult && (
              <div className="space-y-3 rounded-xl border border-cyan-500/20 bg-slate-900/60 p-4 text-xs">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="font-mono text-cyan-300">
                    status={orchResult.status} • intent={orchResult.intent} • lang={orchResult.language.label}
                  </span>
                  {orchResult.model_used && <span className="font-mono text-slate-400">{orchResult.model_used}</span>}
                </div>
                {orchResult.response && <p className="whitespace-pre-wrap text-sm text-slate-100">{orchResult.response}</p>}
                {orchResult.model_error && (
                  <p className="rounded bg-amber-950/40 px-3 py-2 text-amber-200">{orchResult.model_error}</p>
                )}
                <div className="space-y-1">
                  <div className="font-mono text-[10px] uppercase text-slate-400">Real Agent Trace</div>
                  {orchResult.agent_trace.map((t) => (
                    <div key={t.run_id} className="flex justify-between rounded bg-slate-950/70 px-3 py-1.5 font-mono text-[11px]">
                      <span>{t.agent}: {t.summary}</span>
                      <span className={t.status === 'ok' ? 'text-emerald-300' : 'text-rose-300'}>{t.status}</span>
                    </div>
                  ))}
                </div>
                {orchResult.citations.length > 0 && (
                  <div className="space-y-1">
                    <div className="font-mono text-[10px] uppercase text-slate-400">Verified Citations</div>
                    {orchResult.citations.map((c, idx) => (
                      <div key={idx} className="rounded bg-slate-950/70 px-3 py-1.5 text-[11px] text-cyan-200">
                        [{c.title}] {c.source_url || c.path} (score {c.score})
                      </div>
                    ))}
                  </div>
                )}
              </div>
            )}
          </div>
        )}

        {tab === 'agents' && (
          <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
            <div className="rounded-xl border border-cyan-500/20 bg-slate-900/60 p-4 space-y-2.5">
              <div className="flex items-center gap-2 text-xs font-semibold uppercase text-cyan-200">
                <Bot className="h-4 w-4" /> Registered Specialized Agents ({agents.length})
              </div>
              {agents.map((a) => (
                <div key={a.name} className="flex items-start justify-between gap-2 rounded-lg bg-slate-950/70 p-3 text-xs">
                  <div>
                    <div className="font-semibold text-cyan-200">{a.role}</div>
                    <div className="mt-0.5 text-[11px] text-slate-400">{a.description}</div>
                  </div>
                  <button
                    type="button"
                    onClick={() => brainApi.runAgent(a.name, 'Status check').then(loadAll)}
                    className="shrink-0 rounded border border-cyan-500/30 px-2 py-1 text-[10px] text-cyan-200 hover:bg-cyan-500/20"
                  >
                    Run
                  </button>
                </div>
              ))}
            </div>

            <div className="rounded-xl border border-cyan-500/20 bg-slate-900/60 p-4 space-y-2">
              <div className="flex items-center gap-2 text-xs font-semibold uppercase text-cyan-200">
                <Activity className="h-4 w-4" /> Real Execution History ({runs.length})
              </div>
              {runs.length === 0 && <p className="text-xs text-slate-500">No agent runs recorded yet.</p>}
              {runs.map((r) => (
                <div key={r.id} className="rounded-lg bg-slate-950/70 px-3 py-2 font-mono text-[11px]">
                  <div className="flex justify-between">
                    <span className="text-cyan-300">{r.agent_name}</span>
                    <span className={r.status === 'ok' ? 'text-emerald-300' : 'text-rose-300'}>
                      {r.status} ({r.latency_ms}ms)
                    </span>
                  </div>
                  <div className="mt-0.5 text-slate-400">{r.result_summary}</div>
                </div>
              ))}
            </div>
          </div>
        )}

        {tab === 'language' && (
          <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
            <div className="space-y-4">
              <div className="rounded-xl border border-cyan-500/20 bg-slate-900/60 p-4 space-y-2">
                <h2 className="text-xs font-semibold uppercase text-cyan-200">Detect Telugu / English / Roman Telugu</h2>
                <div className="flex gap-2">
                  <input
                    value={langText}
                    onChange={(e) => setLangText(e.target.value)}
                    placeholder="Try: namaskaram ela unnaru or నమస్కారం"
                    className="flex-1 rounded-lg border border-cyan-500/25 bg-slate-950 px-3 py-2 text-xs outline-none"
                  />
                  <button
                    type="button"
                    onClick={async () => {
                      const d = await brainApi.detectLanguage(langText);
                      setLangDetected(`${d.label} (${d.language})`);
                    }}
                    className="rounded-lg bg-cyan-500/20 px-3 py-2 text-xs text-cyan-200"
                  >
                    Detect
                  </button>
                </div>
                {langDetected && <div className="font-mono text-xs text-emerald-300">{langDetected}</div>}
              </div>

              <div className="rounded-xl border border-cyan-500/20 bg-slate-900/60 p-4 space-y-2">
                <h2 className="text-xs font-semibold uppercase text-cyan-200">Approved Telugu-English Glossary</h2>
                <div className="flex gap-2">
                  <input value={newTerm} onChange={(e) => setNewTerm(e.target.value)} placeholder="English term" className="w-1/2 rounded-lg border border-cyan-500/25 bg-slate-950 px-3 py-1.5 text-xs" />
                  <input value={newTrans} onChange={(e) => setNewTrans(e.target.value)} placeholder="తెలుగు" className="w-1/2 rounded-lg border border-cyan-500/25 bg-slate-950 px-3 py-1.5 text-xs" />
                </div>
                <button
                  type="button"
                  onClick={async () => {
                    if (!newTerm.trim() || !newTrans.trim()) return;
                    await brainApi.learnTerm(newTerm, newTrans, 'en', 'te');
                    setNewTerm('');
                    setNewTrans('');
                    loadAll();
                  }}
                  className="rounded-lg bg-cyan-500/20 px-3 py-1.5 text-xs text-cyan-200"
                >
                  Save Term
                </button>
                <div className="space-y-1 pt-2">
                  {terms.map((t) => (
                    <div key={t.id} className="rounded bg-slate-950/70 px-3 py-1.5 text-xs">
                      {t.term} → <span className="text-cyan-300">{t.translation}</span>
                    </div>
                  ))}
                </div>
              </div>
            </div>

            <div className="rounded-xl border border-cyan-500/20 bg-slate-900/60 p-4 space-y-2">
              <h2 className="text-xs font-semibold uppercase text-cyan-200">User-Approved Grammar &amp; Phrasing Corrections</h2>
              <input value={origCorr} onChange={(e) => setOrigCorr(e.target.value)} placeholder="Original phrasing" className="w-full rounded-lg border border-cyan-500/25 bg-slate-950 px-3 py-1.5 text-xs" />
              <input value={fixedCorr} onChange={(e) => setFixedCorr(e.target.value)} placeholder="Corrected phrasing" className="w-full rounded-lg border border-cyan-500/25 bg-slate-950 px-3 py-1.5 text-xs" />
              <button
                type="button"
                onClick={async () => {
                  if (!origCorr.trim() || !fixedCorr.trim()) return;
                  await brainApi.addCorrection('te-en', origCorr, fixedCorr);
                  setOrigCorr('');
                  setFixedCorr('');
                  loadAll();
                }}
                className="rounded-lg bg-cyan-500/20 px-3 py-1.5 text-xs text-cyan-200"
              >
                Save Correction
              </button>
              <div className="space-y-1.5 pt-2">
                {corrections.map((c) => (
                  <div key={c.id} className="rounded bg-slate-950/70 px-3 py-2 text-xs">
                    <span className="text-slate-400 line-through">{c.original_text}</span> →{' '}
                    <span className="text-emerald-300">{c.corrected_text}</span>
                  </div>
                ))}
              </div>
            </div>
          </div>
        )}

        {tab === 'research' && (
          <div className="space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-cyan-500/20 bg-slate-900/60 p-4 text-xs">
              <div>
                <div>
                  Internet Updates:{' '}
                  <strong className={status?.internet_updates_enabled ? 'text-emerald-300' : 'text-amber-300'}>
                    {status?.internet_updates_enabled ? 'ENABLED' : 'Disabled (opt-in)'}
                  </strong>{' '}
                  • Scheduler: <strong>{status?.updates.paused ? 'PAUSED' : 'Ready'}</strong>
                </div>
                {dailySummary && (
                  <div className="mt-1 text-slate-400">
                    Daily: {dailySummary.indexed_count} indexed, {dailySummary.chunks_added} chunks, {dailySummary.error_count} errors
                  </div>
                )}
              </div>
              <button
                type="button"
                onClick={() => (status?.updates.paused ? brainApi.resumeUpdates() : brainApi.pauseUpdates()).then(loadAll)}
                className="inline-flex items-center gap-1.5 rounded-lg border border-cyan-500/30 px-3 py-1.5 text-cyan-200"
              >
                {status?.updates.paused ? <Play className="h-3.5 w-3.5" /> : <Pause className="h-3.5 w-3.5" />}
                {status?.updates.paused ? 'Resume Updates' : 'Pause Updates'}
              </button>
            </div>

            <div className="flex gap-2">
              <input value={refreshUrl} onChange={(e) => setRefreshUrl(e.target.value)} className="flex-1 rounded-lg border border-cyan-500/25 bg-slate-950 px-3 py-2 font-mono text-xs" />
              <button
                type="button"
                onClick={async () => {
                  try {
                    await brainApi.refreshUrl(refreshUrl);
                    loadAll();
                  } catch (err) {
                    setError(err instanceof Error ? err.message : 'Refresh blocked/failed.');
                  }
                }}
                className="rounded-lg bg-cyan-500/20 px-4 py-2 text-xs font-semibold text-cyan-200"
              >
                Refresh Source
              </button>
            </div>

            <div className="rounded-xl border border-cyan-500/20 bg-slate-900/60 p-4 space-y-2 text-xs">
              <h3 className="font-semibold uppercase text-cyan-200">Scheduled Refresh Sources (HTTPS Allowlist)</h3>
              <div className="flex gap-2">
                <input
                  value={schedInput}
                  onChange={(e) => setSchedInput(e.target.value)}
                  placeholder="https://docs.python.org/3/, https://fastapi.tiangolo.com/"
                  className="flex-1 rounded-lg border border-cyan-500/25 bg-slate-950 px-3 py-1.5 font-mono text-xs"
                />
                <button
                  type="button"
                  onClick={async () => {
                    const urls = schedInput.split(',').map((u) => u.trim()).filter(Boolean);
                    try {
                      await brainApi.setScheduledSources(urls);
                      setSchedInput('');
                      loadAll();
                    } catch (err) {
                      setError(err instanceof Error ? err.message : 'Invalid scheduled source URL.');
                    }
                  }}
                  className="rounded-lg bg-cyan-500/20 px-3 py-1.5 text-cyan-200"
                >
                  Save Schedule
                </button>
              </div>
              <div className="font-mono text-[11px] text-slate-400">
                Active: {status?.updates.scheduled_sources?.length ? status.updates.scheduled_sources.join(', ') : 'None configured'}
              </div>
            </div>

            <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
              <div className="rounded-xl border border-cyan-500/20 bg-slate-900/60 p-4 space-y-2">
                <h3 className="text-xs font-semibold uppercase text-cyan-200">Indexed Knowledge ({docs.length})</h3>
                {docs.map((d) => (
                  <div key={d.id} className="flex items-center justify-between gap-2 rounded bg-slate-950/70 px-3 py-2 text-xs">
                    <div className="min-w-0">
                      <div className="truncate font-semibold text-cyan-200">{d.title}</div>
                      <div className="truncate font-mono text-[10px] text-slate-400">
                        {d.chunk_count} ch • {d.verified_source ? 'verified' : 'local'} • {d.is_stale ? 'stale' : 'fresh'}
                      </div>
                    </div>
                    <button
                      type="button"
                      onClick={() => brainApi.deleteDocument(d.id).then(loadAll)}
                      className="text-slate-400 hover:text-rose-300"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  </div>
                ))}
              </div>

              <div className="rounded-xl border border-cyan-500/20 bg-slate-900/60 p-4 space-y-2">
                <h3 className="text-xs font-semibold uppercase text-cyan-200">Update History</h3>
                {updateHistory.length === 0 && <p className="text-xs text-slate-500">No internet refresh events yet.</p>}
                {updateHistory.map((u) => (
                  <div key={u.id} className="rounded bg-slate-950/70 px-3 py-2 font-mono text-[11px]">
                    <div className="flex justify-between">
                      <span className="truncate text-cyan-200">{u.domain}</span>
                      <span className={u.status === 'indexed' ? 'text-emerald-300' : 'text-rose-300'}>{u.status}</span>
                    </div>
                    <div className="text-slate-400">{u.summary}</div>
                  </div>
                ))}
              </div>
            </div>
          </div>
        )}

        {tab === 'training' && (
          <div className="space-y-4">
            <div className="rounded-xl border border-amber-500/30 bg-amber-950/25 p-3 text-xs text-amber-200">
              Knowledge updates update JOHN&apos;s searchable database (RAG), NOT model weights. Actual model training uses approved datasets + offline QLoRA and requires human approval before deployment.
            </div>

            <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
              <div className="rounded-xl border border-cyan-500/20 bg-slate-900/60 p-4 space-y-2">
                <h3 className="text-xs font-semibold uppercase text-cyan-200">Open Knowledge Gaps ({gaps.length})</h3>
                {gaps.length === 0 && <p className="text-xs text-slate-500">No open knowledge gaps.</p>}
                {gaps.map((g) => (
                  <div key={g.id} className="flex items-center justify-between rounded bg-slate-950/70 px-3 py-2 text-xs">
                    <span>{g.query_or_topic}</span>
                    <button
                      type="button"
                      onClick={() => brainApi.resolveGap(g.id).then(loadAll)}
                      className="text-emerald-300"
                    >
                      Resolve
                    </button>
                  </div>
                ))}
              </div>

              <div className="rounded-xl border border-cyan-500/20 bg-slate-900/60 p-4 space-y-2">
                <h3 className="text-xs font-semibold uppercase text-cyan-200">Approved Datasets ({datasets.length})</h3>
                <div className="flex gap-2">
                  <input value={dsName} onChange={(e) => setDsName(e.target.value)} placeholder="New Telugu-English dataset name" className="flex-1 rounded border border-cyan-500/25 bg-slate-950 px-3 py-1.5 text-xs" />
                  <button
                    type="button"
                    onClick={async () => {
                      if (!dsName.trim()) return;
                      await brainApi.createDataset(dsName, 'en,te');
                      setDsName('');
                      loadAll();
                    }}
                    className="rounded bg-cyan-500/20 px-3 py-1.5 text-xs text-cyan-200"
                  >
                    Create
                  </button>
                </div>
                {datasets.map((d) => (
                  <div key={d.id} className="rounded bg-slate-950/70 px-3 py-2 text-xs">
                    <strong>{d.name}</strong> ({d.languages}) • {d.sample_count} sample(s)
                  </div>
                ))}
              </div>
            </div>

            <div className="rounded-xl border border-cyan-500/20 bg-slate-900/60 p-4 space-y-2">
              <div className="flex items-center justify-between">
                <h3 className="text-xs font-semibold uppercase text-cyan-200">Model Versions &amp; Rollback</h3>
                <button
                  type="button"
                  onClick={() => brainApi.qloraConfig().then(setQlora)}
                  className="rounded border border-cyan-500/30 px-2.5 py-1 text-[11px] text-cyan-200"
                >
                  View QLoRA Recipe (6 GB VRAM)
                </button>
              </div>
              {models.length === 0 && <p className="text-xs text-slate-500">No fine-tuned candidate versions registered yet.</p>}
              {models.map((m) => (
                <div key={m.id} className="flex items-center justify-between rounded bg-slate-950/70 px-3 py-2 text-xs">
                  <span className="font-mono">
                    {m.version_tag} ({m.base_model}) • <strong className="text-cyan-300">{m.status}</strong>
                  </span>
                  <div className="flex gap-2">
                    {m.status === 'candidate' && (
                      <button type="button" onClick={() => brainApi.approveModel(m.id).then(loadAll)} className="text-emerald-300">Approve</button>
                    )}
                    {m.status === 'approved' && (
                      <button type="button" onClick={() => brainApi.deployModel(m.id).then(loadAll)} className="text-cyan-300">Deploy</button>
                    )}
                    {m.status === 'rolled_back' && (
                      <button type="button" onClick={() => brainApi.rollbackModel(m.id).then(loadAll)} className="text-amber-300">Rollback Here</button>
                    )}
                  </div>
                </div>
              ))}
              {qlora && (
                <pre className="mt-2 max-h-48 overflow-auto rounded bg-slate-950 p-3 font-mono text-[10px] text-cyan-200">
                  {JSON.stringify(qlora, null, 2)}
                </pre>
              )}
            </div>
          </div>
        )}

        {tab === 'security' && (
          <div className="space-y-4">
            <div className="rounded-xl border border-cyan-500/20 bg-slate-900/60 p-4 text-xs">
              Read-only: <strong>{String(status?.read_only_mode ?? '—')}</strong> • Cloud:{' '}
              <strong>{String(status?.cloud_enabled ?? '—')}</strong> • Internet Updates:{' '}
              <strong>{String(status?.internet_updates_enabled ?? '—')}</strong> • Emergency Stop:{' '}
              <strong>{String(status?.emergency_stop_active ?? '—')}</strong>
            </div>

            <div className="rounded-xl border border-cyan-500/20 bg-slate-900/60 p-4 space-y-2">
              <div className="flex items-center gap-2 text-xs font-semibold uppercase text-cyan-200">
                <CheckSquare className="h-4 w-4" /> Pending Approvals ({approvals.length})
              </div>
              {approvals.length === 0 && <p className="text-xs text-slate-500">No pending approvals.</p>}
              {approvals.map((a) => (
                <div key={a.id} className="flex items-center justify-between rounded bg-slate-950/70 px-3 py-2 text-xs">
                  <span className="font-mono">task={a.task_id} hash={a.plan_hash.slice(0, 12)}...</span>
                  <div className="flex gap-2">
                    <button type="button" onClick={() => brainApi.approve(a.id).then(loadAll)} className="rounded bg-emerald-500/20 px-2 py-1 text-emerald-200">Approve</button>
                    <button type="button" onClick={() => brainApi.reject(a.id).then(loadAll)} className="rounded bg-rose-500/20 px-2 py-1 text-rose-200">Reject</button>
                  </div>
                </div>
              ))}
            </div>

            <div className="rounded-xl border border-cyan-500/20 bg-slate-900/60 p-4 space-y-1.5">
              <h3 className="text-xs font-semibold uppercase text-cyan-200">Sanitized Audit Log</h3>
              {auditEvents.map((ev) => (
                <div key={ev.id} className="flex justify-between rounded bg-slate-950/70 px-3 py-1.5 font-mono text-[11px]">
                  <span>{ev.event_type}.{ev.action} <span className="text-slate-400">{ev.details}</span></span>
                  <span className="text-cyan-300">{ev.status}</span>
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
