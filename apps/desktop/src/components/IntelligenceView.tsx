import { FormEvent, useCallback, useEffect, useState } from 'react';
import {
  CalendarClock,
  CheckCircle2,
  Globe,
  Link2,
  Network,
  Play,
  PlugZap,
  Plus,
  RefreshCw,
  ShieldAlert,
  Sparkles,
  Trash2,
  Workflow,
} from 'lucide-react';
import { api } from '../lib/api';
import { MessageBody } from './MessageBody';
import type { AgentRoutine, AutonomousRunResult, KgEntity, KgGraph } from '../types';

type SubTab = 'loop' | 'graph' | 'routines' | 'research' | 'mcp';

const ENTITY_TYPES: KgEntity['entity_type'][] = [
  'project',
  'person',
  'tool',
  'goal',
  'preference',
  'concept',
  'decision',
];

export function IntelligenceView() {
  const [subTab, setSubTab] = useState<SubTab>('loop');
  const [error, setError] = useState<string | null>(null);

  // Plan -> Execute -> Verify loop state
  const [goal, setGoal] = useState('');
  const [useLlm, setUseLlm] = useState(true);
  const [solving, setSolving] = useState(false);
  const [latestRun, setLatestRun] = useState<AutonomousRunResult | null>(null);
  const [runs, setRuns] = useState<AutonomousRunResult[]>([]);

  // Knowledge Graph state
  const [graph, setGraph] = useState<KgGraph>({
    entity_count: 0,
    relation_count: 0,
    entities: [],
    relations: [],
  });
  const [entName, setEntName] = useState('');
  const [entType, setEntType] = useState<KgEntity['entity_type']>('project');
  const [entSummary, setEntSummary] = useState('');
  const [relSrc, setRelSrc] = useState<string>('');
  const [relName, setRelName] = useState('uses');
  const [relDst, setRelDst] = useState<string>('');
  const [recallQuery, setRecallQuery] = useState('');
  const [recallFacts, setRecallFacts] = useState<string[] | null>(null);

  // Routines state
  const [routines, setRoutines] = useState<AgentRoutine[]>([]);
  const [runningRoutineId, setRunningRoutineId] = useState<number | null>(null);
  const [routineBanner, setRoutineBanner] = useState<string | null>(null);
  const [rtName, setRtName] = useState('');
  const [rtChannel, setRtChannel] = useState('general');
  const [rtAgent, setRtAgent] = useState('master');
  const [rtPrompt, setRtPrompt] = useState('');
  const [rtCadence, setRtCadence] = useState<AgentRoutine['cadence']>('daily');

  // Web Research state
  const [resUrl, setResUrl] = useState('');
  const [resSaveKg, setResSaveKg] = useState(false);
  const [fetchingWeb, setFetchingWeb] = useState(false);
  const [webResult, setWebResult] = useState<{
    url: string;
    title: string;
    char_count: number;
    untrusted_notice: string;
    markdown: string;
    saved_kg_entity_id: number | null;
  } | null>(null);

  // MCP Servers state
  const [mcpInfo, setMcpInfo] = useState<{
    sdk: { installed: boolean; version: string | null };
    allowed_stdio_commands: string[];
    servers: Array<{
      id: number;
      name: string;
      transport: 'stdio' | 'streamable_http';
      command_or_url: string;
      args: string[];
      enabled: boolean;
      last_status: string;
      last_tool_count: number;
    }>;
  } | null>(null);
  const [mcpName, setMcpName] = useState('');
  const [mcpTransport, setMcpTransport] = useState<'stdio' | 'streamable_http'>('stdio');
  const [mcpTarget, setMcpTarget] = useState('npx');
  const [mcpArgs, setMcpArgs] = useState('');
  const [discoveredTools, setDiscoveredTools] = useState<
    Record<number, Array<{ name: string; description: string }>>
  >({});

  // GitHub MCP Auto-Learn Catalog state
  const [mcpQuery, setMcpQuery] = useState('topic:mcp-server');
  const [mcpLearning, setMcpLearning] = useState(false);
  const [mcpCatalogCategory, setMcpCatalogCategory] = useState('all');
  const [mcpCatalog, setMcpCatalog] = useState<{
    count: number;
    categories: string[];
    entries: Array<{
      id: number;
      repo_full_name: string;
      name: string;
      description: string;
      html_url: string;
      stars: number;
      language: string;
      category: string;
      readme_summary: string;
      suggested_command: string;
      suggested_args: string[];
      learned_into_kg: boolean;
    }>;
  }>({ count: 0, categories: [], entries: [] });
  const [mcpLearnBanner, setMcpLearnBanner] = useState<string | null>(null);

  const loadAll = useCallback(async () => {
    try {
      const [rRes, gRes, rtRes, mRes, cRes] = await Promise.all([
        api.intelligenceRuns(15),
        api.kgGraph(),
        api.listRoutines(),
        api.mcpStatus().catch(() => null),
        api.mcpCatalog(mcpCatalogCategory).catch(() => null),
      ]);
      setRuns(rRes.runs);
      setGraph(gRes);
      setRoutines(rtRes.routines);
      if (mRes) setMcpInfo(mRes);
      if (cRes) setMcpCatalog(cRes);
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to load intelligence modules.');
    }
  }, [mcpCatalogCategory]);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  const handleSolve = async (e: FormEvent) => {
    e.preventDefault();
    if (!goal.trim() || solving) return;
    setSolving(true);
    setError(null);
    try {
      const res = await api.intelligenceSolve(goal.trim(), useLlm);
      setLatestRun(res);
      setRuns((prev) => [res, ...prev.filter((r) => r.run_id !== res.run_id)]);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Autonomous loop failed.');
    } finally {
      setSolving(false);
    }
  };

  const handleAddEntity = async (e: FormEvent) => {
    e.preventDefault();
    if (!entName.trim()) return;
    try {
      await api.kgCreateEntity({
        name: entName.trim(),
        entity_type: entType,
        summary: entSummary.trim(),
      });
      setEntName('');
      setEntSummary('');
      loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not add entity.');
    }
  };

  const handleAddRelation = async (e: FormEvent) => {
    e.preventDefault();
    const sId = Number(relSrc);
    const tId = Number(relDst);
    if (!sId || !tId || !relName.trim()) return;
    try {
      await api.kgCreateRelation({ source_id: sId, relation: relName.trim(), target_id: tId });
      loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not add relation.');
    }
  };

  const handleRecall = async (e: FormEvent) => {
    e.preventDefault();
    try {
      const res = await api.kgRecall(recallQuery.trim());
      setRecallFacts(res.facts);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Recall failed.');
    }
  };

  const handleRunRoutine = async (id: number) => {
    setRunningRoutineId(id);
    setRoutineBanner(null);
    try {
      const res = await api.runRoutineNow(id);
      setRoutineBanner(`Posted to #${res.routine.channel_slug}: ${res.routine.last_summary}`);
      loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Routine run failed.');
    } finally {
      setRunningRoutineId(null);
    }
  };

  const handleCreateRoutine = async (e: FormEvent) => {
    e.preventDefault();
    if (!rtName.trim() || !rtPrompt.trim()) return;
    try {
      await api.createRoutine({
        name: rtName.trim(),
        channel_slug: rtChannel,
        agent_name: rtAgent,
        prompt: rtPrompt.trim(),
        cadence: rtCadence,
        interval_hours: rtCadence === 'weekly' ? 168 : 24,
        enabled: true,
      });
      setRtName('');
      setRtPrompt('');
      loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not create routine.');
    }
  };

  const handleFetchWeb = async (e: FormEvent) => {
    e.preventDefault();
    if (!resUrl.trim() || fetchingWeb) return;
    setFetchingWeb(true);
    setError(null);
    try {
      const res = await api.researchFetch(resUrl.trim(), resSaveKg);
      setWebResult(res);
      if (res.saved_kg_entity_id) loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Web fetch failed.');
    } finally {
      setFetchingWeb(false);
    }
  };

  const handleAddMcp = async (e: FormEvent) => {
    e.preventDefault();
    if (!mcpName.trim() || !mcpTarget.trim()) return;
    setError(null);
    try {
      await api.mcpAddServer({
        name: mcpName.trim(),
        transport: mcpTransport,
        command_or_url: mcpTarget.trim(),
        args: mcpArgs.trim() ? mcpArgs.trim().split(/\s+/) : [],
      });
      setMcpName('');
      setMcpArgs('');
      loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not add MCP server.');
    }
  };

  const handleDiscoverMcp = async (id: number) => {
    setError(null);
    try {
      const res = await api.mcpDiscoverTools(id);
      setDiscoveredTools((prev) => ({ ...prev, [id]: res.tools }));
      loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to discover MCP tools.');
    }
  };

  const handleLearnMcpsFromGithub = async (e: FormEvent) => {
    e.preventDefault();
    if (mcpLearning) return;
    setMcpLearning(true);
    setMcpLearnBanner(null);
    setError(null);
    try {
      const res = await api.mcpDiscoverGithub({
        query: mcpQuery.trim() || 'topic:mcp-server',
        limit: 12,
        save_to_kg: true,
        post_to_chat: true,
      });
      setMcpLearnBanner(
        `Learned ${res.learned_count} MCP repos (${res.added} new, ${res.updated} updated) from ${res.total_github_matches.toLocaleString()} GitHub matches. Saved to Knowledge Graph & posted to #general.`
      );
      loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'GitHub MCP discovery failed.');
    } finally {
      setMcpLearning(false);
    }
  };

  return (
    <div className="flex h-full min-h-0 flex-col gap-4 overflow-hidden">
      {/* Sub-navigation bar */}
      <div className="glass-panel flex flex-wrap items-center justify-between gap-2 rounded-2xl px-4 py-2.5">
        <div className="flex items-center gap-1.5">
          {[
            { id: 'loop' as SubTab, label: 'Plan → Verify Loop', icon: Workflow },
            { id: 'graph' as SubTab, label: `Knowledge Graph (${graph.entity_count})`, icon: Network },
            { id: 'routines' as SubTab, label: `Routines (${routines.length})`, icon: CalendarClock },
            { id: 'research' as SubTab, label: 'Web Research', icon: Globe },
            { id: 'mcp' as SubTab, label: `MCP Servers (${mcpInfo?.servers.length ?? 0})`, icon: PlugZap },
          ].map(({ id, label, icon: Icon }) => (
            <button
              key={id}
              type="button"
              onClick={() => setSubTab(id)}
              className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium transition ${
                subTab === id
                  ? 'bg-sky-500/15 text-sky-200 ring-1 ring-sky-500/35'
                  : 'text-slate-400 hover:bg-slate-800/60 hover:text-slate-200'
              }`}
            >
              <Icon className="h-3.5 w-3.5" /> {label}
            </button>
          ))}
        </div>

        <button
          type="button"
          onClick={loadAll}
          className="rounded-lg border border-slate-700/80 p-1.5 text-slate-300 transition hover:bg-slate-800"
          title="Refresh"
        >
          <RefreshCw className="h-3.5 w-3.5" />
        </button>
      </div>

      {error && (
        <div className="rounded-xl border border-rose-500/35 bg-rose-950/35 px-4 py-2 text-xs text-rose-200">
          {error}
        </div>
      )}

      {/* TAB 1: Plan -> Execute -> Verify -> Retry */}
      {subTab === 'loop' && (
        <div className="grid min-h-0 flex-1 grid-cols-1 gap-4 lg:grid-cols-12">
          <section className="glass-panel flex min-h-0 flex-col rounded-2xl p-5 lg:col-span-8">
            <div className="flex items-center justify-between">
              <div>
                <h2 className="text-sm font-semibold tracking-tight text-white">
                  Autonomous Task Loop
                </h2>
                <p className="mt-0.5 text-xs text-slate-400">
                  Breaks a goal into verified read-only steps; holds any risky action for approval.
                </p>
              </div>
              <label className="flex cursor-pointer items-center gap-1.5 rounded-lg border border-slate-700/80 bg-slate-900 px-2.5 py-1 text-[11px] text-slate-300">
                <input
                  type="checkbox"
                  checked={useLlm}
                  onChange={(e) => setUseLlm(e.target.checked)}
                  className="accent-sky-400"
                />
                <Sparkles className="h-3 w-3 text-sky-400" /> Synthesize with LLM
              </label>
            </div>

            <form onSubmit={handleSolve} className="mt-3 flex gap-2">
              <input
                value={goal}
                onChange={(e) => setGoal(e.target.value)}
                placeholder="e.g. Check my GPU & system health and plan a Python code review"
                className="h-10 flex-1 rounded-xl border border-slate-700/80 bg-slate-900 px-3.5 text-xs text-slate-100 placeholder-slate-500 outline-none focus:border-sky-500"
              />
              <button
                type="submit"
                disabled={solving || !goal.trim()}
                className="inline-flex h-10 items-center gap-1.5 rounded-xl bg-sky-500 px-4 text-xs font-semibold text-slate-950 transition hover:bg-sky-400 disabled:opacity-40"
              >
                <Play className="h-3.5 w-3.5" /> {solving ? 'Running…' : 'Solve'}
              </button>
            </form>

            <div className="mt-4 min-h-0 flex-1 space-y-3 overflow-y-auto pr-1">
              {!latestRun ? (
                <p className="py-10 text-center text-xs text-slate-500">
                  Enter any goal above to watch JOHN execute a verified Plan → Execute → Verify loop.
                </p>
              ) : (
                <>
                  <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-4">
                    <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
                      <span className="text-xs font-semibold text-white">Verified Outcome</span>
                      <div className="flex items-center gap-2 font-mono text-[10px]">
                        <span className="text-slate-400 tabular-nums">
                          {latestRun.verified_steps}/{latestRun.step_count} verified ·{' '}
                          {latestRun.duration_ms}ms
                        </span>
                        <span
                          className={`rounded px-1.5 py-0.5 uppercase ${
                            latestRun.status === 'completed'
                              ? 'bg-emerald-500/15 text-emerald-300'
                              : latestRun.status === 'needs_approval'
                              ? 'bg-amber-500/15 text-amber-300'
                              : 'bg-rose-500/15 text-rose-300'
                          }`}
                        >
                          {latestRun.status}
                        </span>
                      </div>
                    </div>
                    <div className="text-[13px] text-slate-200">
                      <MessageBody content={latestRun.summary} />
                    </div>
                  </div>

                  <div className="space-y-2">
                    {latestRun.steps.map((s) => (
                      <div
                        key={s.index}
                        className="flex items-start justify-between gap-3 rounded-xl border border-slate-800/90 bg-slate-900/50 px-3.5 py-2.5 text-xs"
                      >
                        <div className="min-w-0">
                          <div className="flex items-center gap-2 font-medium text-slate-100">
                            {s.status === 'ok' ? (
                              <CheckCircle2 className="h-3.5 w-3.5 shrink-0 text-emerald-400" />
                            ) : s.status === 'needs_approval' || s.status === 'blocked' ? (
                              <ShieldAlert className="h-3.5 w-3.5 shrink-0 text-amber-400" />
                            ) : (
                              <span className="h-2 w-2 shrink-0 rounded-full bg-slate-500" />
                            )}
                            <span>
                              {s.index}. {s.title}
                            </span>
                          </div>
                          <div className="mt-1 pl-5 text-[11px] text-slate-400">{s.summary}</div>
                        </div>
                        <span className="shrink-0 font-mono text-[10px] tabular-nums text-slate-500">
                          {s.duration_ms}ms
                        </span>
                      </div>
                    ))}
                  </div>
                </>
              )}
            </div>
          </section>

          <aside className="glass-panel flex min-h-0 flex-col rounded-2xl p-4 lg:col-span-4">
            <h3 className="text-xs font-semibold text-white">Recent Runs</h3>
            <div className="mt-3 min-h-0 flex-1 space-y-2 overflow-y-auto pr-1">
              {runs.length === 0 && (
                <p className="text-xs text-slate-500">No task loop runs recorded yet.</p>
              )}
              {runs.map((r) => (
                <button
                  key={r.run_id}
                  type="button"
                  onClick={() => setLatestRun(r)}
                  className={`w-full rounded-xl border p-3 text-left transition ${
                    latestRun?.run_id === r.run_id
                      ? 'border-sky-500/45 bg-sky-500/10'
                      : 'border-slate-800 bg-slate-900/60 hover:border-slate-600'
                  }`}
                >
                  <div className="truncate text-xs font-medium text-slate-100">{r.goal}</div>
                  <div className="mt-1 flex items-center justify-between font-mono text-[10px] text-slate-500">
                    <span>
                      {r.verified_steps}/{r.step_count} steps
                    </span>
                    <span className="uppercase text-slate-400">{r.status}</span>
                  </div>
                </button>
              ))}
            </div>
          </aside>
        </div>
      )}

      {/* TAB 2: Knowledge Graph */}
      {subTab === 'graph' && (
        <div className="grid min-h-0 flex-1 grid-cols-1 gap-4 lg:grid-cols-12">
          <section className="glass-panel flex min-h-0 flex-col gap-4 overflow-y-auto rounded-2xl p-5 lg:col-span-5">
            <div>
              <h2 className="text-sm font-semibold text-white">Add Entity</h2>
              <form onSubmit={handleAddEntity} className="mt-2 space-y-2">
                <div className="flex gap-2">
                  <input
                    value={entName}
                    onChange={(e) => setEntName(e.target.value)}
                    placeholder="Entity name (e.g. JOHN AI)"
                    className="h-9 flex-1 rounded-lg border border-slate-700/80 bg-slate-900 px-3 text-xs text-slate-100 outline-none focus:border-sky-500"
                  />
                  <select
                    value={entType}
                    onChange={(e) => setEntType(e.target.value as KgEntity['entity_type'])}
                    className="h-9 rounded-lg border border-slate-700/80 bg-slate-900 px-2 text-xs text-slate-200"
                  >
                    {ENTITY_TYPES.map((t) => (
                      <option key={t} value={t}>
                        {t}
                      </option>
                    ))}
                  </select>
                </div>
                <input
                  value={entSummary}
                  onChange={(e) => setEntSummary(e.target.value)}
                  placeholder="Short fact or description (no secrets)"
                  className="h-9 w-full rounded-lg border border-slate-700/80 bg-slate-900 px-3 text-xs text-slate-100 outline-none focus:border-sky-500"
                />
                <button
                  type="submit"
                  disabled={!entName.trim()}
                  className="inline-flex items-center gap-1.5 rounded-lg bg-sky-500 px-3.5 py-1.5 text-xs font-semibold text-slate-950 transition hover:bg-sky-400 disabled:opacity-40"
                >
                  <Plus className="h-3.5 w-3.5" /> Save Entity
                </button>
              </form>
            </div>

            <div className="border-t border-slate-800 pt-4">
              <h2 className="text-sm font-semibold text-white">Link Relation</h2>
              <form onSubmit={handleAddRelation} className="mt-2 space-y-2">
                <div className="grid grid-cols-3 gap-2">
                  <select
                    value={relSrc}
                    onChange={(e) => setRelSrc(e.target.value)}
                    className="h-9 rounded-lg border border-slate-700/80 bg-slate-900 px-2 text-xs text-slate-200"
                  >
                    <option value="">Source…</option>
                    {graph.entities.map((e) => (
                      <option key={e.id} value={e.id}>
                        {e.name}
                      </option>
                    ))}
                  </select>
                  <input
                    value={relName}
                    onChange={(e) => setRelName(e.target.value)}
                    placeholder="uses"
                    className="h-9 rounded-lg border border-slate-700/80 bg-slate-900 px-2.5 text-xs text-slate-100"
                  />
                  <select
                    value={relDst}
                    onChange={(e) => setRelDst(e.target.value)}
                    className="h-9 rounded-lg border border-slate-700/80 bg-slate-900 px-2 text-xs text-slate-200"
                  >
                    <option value="">Target…</option>
                    {graph.entities.map((e) => (
                      <option key={e.id} value={e.id}>
                        {e.name}
                      </option>
                    ))}
                  </select>
                </div>
                <button
                  type="submit"
                  disabled={!relSrc || !relDst || !relName.trim()}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-800 px-3.5 py-1.5 text-xs font-medium text-white hover:bg-slate-700 disabled:opacity-40"
                >
                  <Link2 className="h-3.5 w-3.5" /> Add Relation
                </button>
              </form>
            </div>

            <div className="border-t border-slate-800 pt-4">
              <h2 className="text-sm font-semibold text-white">Test Recall</h2>
              <form onSubmit={handleRecall} className="mt-2 flex gap-2">
                <input
                  value={recallQuery}
                  onChange={(e) => setRecallQuery(e.target.value)}
                  placeholder="Query connected facts…"
                  className="h-9 flex-1 rounded-lg border border-slate-700/80 bg-slate-900 px-3 text-xs text-slate-100"
                />
                <button
                  type="submit"
                  className="rounded-lg border border-slate-700 bg-slate-800 px-3 text-xs font-medium text-white hover:bg-slate-700"
                >
                  Recall
                </button>
              </form>
              {recallFacts && (
                <div className="mt-2 rounded-lg border border-slate-800 bg-slate-950/70 p-2.5 text-[11px] text-slate-300">
                  {recallFacts.length === 0
                    ? 'No matching facts.'
                    : recallFacts.map((f, i) => (
                        <div key={i} className="py-0.5 font-mono">
                          • {f}
                        </div>
                      ))}
                </div>
              )}
            </div>
          </section>

          <section className="glass-panel flex min-h-0 flex-col gap-4 overflow-y-auto rounded-2xl p-5 lg:col-span-7">
            <div>
              <h3 className="text-xs font-semibold text-slate-300">
                Entities ({graph.entity_count})
              </h3>
              <div className="mt-2 grid grid-cols-1 gap-2 sm:grid-cols-2">
                {graph.entities.length === 0 && (
                  <p className="text-xs text-slate-500">
                    Add entities like your projects, goals, tools, and preferences — JOHN recalls them
                    automatically in Command chat and the Task Loop.
                  </p>
                )}
                {graph.entities.map((ent) => (
                  <div
                    key={ent.id}
                    className="flex items-start justify-between gap-2 rounded-xl border border-slate-800 bg-slate-900/60 p-3"
                  >
                    <div className="min-w-0">
                      <div className="flex items-center gap-2">
                        <span className="truncate text-xs font-semibold text-white">{ent.name}</span>
                        <span className="rounded bg-slate-800 px-1.5 py-0.5 font-mono text-[9px] text-sky-300">
                          {ent.entity_type}
                        </span>
                      </div>
                      {ent.summary && (
                        <p className="mt-1 text-[11px] text-slate-400">{ent.summary}</p>
                      )}
                    </div>
                    <button
                      type="button"
                      onClick={() => api.kgDeleteEntity(ent.id).then(loadAll)}
                      className="text-slate-500 hover:text-rose-300"
                      title="Delete entity"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  </div>
                ))}
              </div>
            </div>

            <div className="border-t border-slate-800 pt-4">
              <h3 className="text-xs font-semibold text-slate-300">
                Relations ({graph.relation_count})
              </h3>
              <div className="mt-2 space-y-1.5">
                {graph.relations.map((rel) => (
                  <div
                    key={rel.id}
                    className="flex items-center justify-between rounded-lg border border-slate-800 bg-slate-900/50 px-3 py-2 text-xs"
                  >
                    <div className="flex flex-wrap items-center gap-2 font-mono text-[11px]">
                      <span className="text-white">{rel.source_name}</span>
                      <span className="rounded bg-sky-500/15 px-1.5 py-0.5 text-sky-300">
                        {rel.relation}
                      </span>
                      <span className="text-white">{rel.target_name}</span>
                    </div>
                    <button
                      type="button"
                      onClick={() => api.kgDeleteRelation(rel.id).then(loadAll)}
                      className="text-slate-500 hover:text-rose-300"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  </div>
                ))}
              </div>
            </div>
          </section>
        </div>
      )}

      {/* TAB 3: Scheduled Agent Routines */}
      {subTab === 'routines' && (
        <div className="grid min-h-0 flex-1 grid-cols-1 gap-4 lg:grid-cols-12">
          <section className="glass-panel flex min-h-0 flex-col rounded-2xl p-5 lg:col-span-8">
            <h2 className="text-sm font-semibold text-white">Scheduled Agent Routines</h2>
            <p className="mt-0.5 text-xs text-slate-400">
              Runs real specialist checks and posts verified updates directly into Agent Chat
              channels.
            </p>
            {routineBanner && (
              <div className="mt-3 rounded-xl border border-emerald-500/35 bg-emerald-950/25 px-3.5 py-2 text-xs text-emerald-200">
                {routineBanner}
              </div>
            )}
            <div className="mt-4 min-h-0 flex-1 space-y-2.5 overflow-y-auto pr-1">
              {routines.map((r) => (
                <div
                  key={r.id}
                  className="rounded-xl border border-slate-800 bg-slate-900/60 p-4"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div>
                      <div className="flex items-center gap-2">
                        <span className="text-xs font-semibold text-white">{r.name}</span>
                        <span className="rounded bg-slate-800 px-1.5 py-0.5 font-mono text-[10px] text-sky-300">
                          #{r.channel_slug} · @{r.agent_name}
                        </span>
                        <span className="rounded bg-slate-800 px-1.5 py-0.5 font-mono text-[10px] text-slate-400">
                          {r.cadence}
                        </span>
                      </div>
                      <p className="mt-1 text-[11px] text-slate-400">{r.prompt}</p>
                    </div>
                    <div className="flex items-center gap-2">
                      <button
                        type="button"
                        onClick={() =>
                          api.updateRoutine(r.id, { enabled: !r.enabled }).then(loadAll)
                        }
                        className={`rounded-lg border px-2.5 py-1 text-[11px] font-medium transition ${
                          r.enabled
                            ? 'border-emerald-500/40 bg-emerald-500/15 text-emerald-200'
                            : 'border-slate-700 bg-slate-900 text-slate-400'
                        }`}
                      >
                        {r.enabled ? 'Enabled' : 'Paused'}
                      </button>
                      <button
                        type="button"
                        disabled={runningRoutineId === r.id}
                        onClick={() => handleRunRoutine(r.id)}
                        className="inline-flex items-center gap-1 rounded-lg bg-sky-500 px-3 py-1 text-[11px] font-semibold text-slate-950 hover:bg-sky-400 disabled:opacity-45"
                      >
                        <Play className="h-3 w-3" />
                        {runningRoutineId === r.id ? 'Running…' : 'Run Now'}
                      </button>
                      <button
                        type="button"
                        onClick={() => api.deleteRoutine(r.id).then(loadAll)}
                        className="text-slate-500 hover:text-rose-300"
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                      </button>
                    </div>
                  </div>
                  {r.last_summary && (
                    <div className="mt-2.5 rounded-lg bg-slate-950/70 px-3 py-2 font-mono text-[10px] text-slate-300">
                      Last ({r.last_status}): {r.last_summary}
                    </div>
                  )}
                </div>
              ))}
            </div>
          </section>

          <aside className="glass-panel rounded-2xl p-5 lg:col-span-4">
            <h3 className="text-sm font-semibold text-white">New Routine</h3>
            <form onSubmit={handleCreateRoutine} className="mt-3 space-y-2.5 text-xs">
              <input
                value={rtName}
                onChange={(e) => setRtName(e.target.value)}
                placeholder="Routine name"
                className="h-9 w-full rounded-lg border border-slate-700/80 bg-slate-900 px-3 text-slate-100"
              />
              <div className="grid grid-cols-2 gap-2">
                <input
                  value={rtChannel}
                  onChange={(e) => setRtChannel(e.target.value)}
                  placeholder="general"
                  className="h-9 rounded-lg border border-slate-700/80 bg-slate-900 px-3 text-slate-100"
                />
                <input
                  value={rtAgent}
                  onChange={(e) => setRtAgent(e.target.value)}
                  placeholder="master"
                  className="h-9 rounded-lg border border-slate-700/80 bg-slate-900 px-3 text-slate-100"
                />
              </div>
              <select
                value={rtCadence}
                onChange={(e) => setRtCadence(e.target.value as AgentRoutine['cadence'])}
                className="h-9 w-full rounded-lg border border-slate-700/80 bg-slate-900 px-2.5 text-slate-200"
              >
                <option value="daily">Daily</option>
                <option value="weekly">Weekly</option>
                <option value="interval_hours">Every 24 hours</option>
              </select>
              <textarea
                rows={3}
                value={rtPrompt}
                onChange={(e) => setRtPrompt(e.target.value)}
                placeholder="What should the agent inspect and report?"
                className="w-full rounded-lg border border-slate-700/80 bg-slate-900 p-2.5 text-slate-100"
              />
              <button
                type="submit"
                disabled={!rtName.trim() || !rtPrompt.trim()}
                className="w-full rounded-xl bg-sky-500 py-2 text-xs font-semibold text-slate-950 hover:bg-sky-400 disabled:opacity-40"
              >
                Create Routine
              </button>
            </form>
          </aside>
        </div>
      )}

      {/* TAB 4: Web Research (SSRF-safe trafilatura reader) */}
      {subTab === 'research' && (
        <div className="glass-panel flex min-h-0 flex-1 flex-col rounded-2xl p-5">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="text-sm font-semibold text-white">Grounded Web Research Reader</h2>
              <p className="mt-0.5 text-xs text-slate-400">
                Extracts clean Markdown with <code className="font-mono">trafilatura</code>. SSRF-protected,
                honors <code className="font-mono">JOHN_STRICT_LOCAL_ONLY</code>.
              </p>
            </div>
            <label className="flex cursor-pointer items-center gap-1.5 rounded-lg border border-slate-700/80 bg-slate-900 px-2.5 py-1 text-[11px] text-slate-300">
              <input
                type="checkbox"
                checked={resSaveKg}
                onChange={(e) => setResSaveKg(e.target.checked)}
                className="accent-sky-400"
              />
              Save summary to Knowledge Graph
            </label>
          </div>

          <form onSubmit={handleFetchWeb} className="mt-3 flex gap-2">
            <input
              value={resUrl}
              onChange={(e) => setResUrl(e.target.value)}
              placeholder="https://docs.python.org/3/whatsnew/3.12.html"
              className="h-10 flex-1 rounded-xl border border-slate-700/80 bg-slate-900 px-3.5 text-xs text-slate-100 placeholder-slate-500 outline-none focus:border-sky-500"
            />
            <button
              type="submit"
              disabled={fetchingWeb || !resUrl.trim()}
              className="inline-flex h-10 items-center gap-1.5 rounded-xl bg-sky-500 px-4 text-xs font-semibold text-slate-950 hover:bg-sky-400 disabled:opacity-40"
            >
              <Globe className="h-3.5 w-3.5" /> {fetchingWeb ? 'Fetching…' : 'Read Page'}
            </button>
          </form>

          <div className="mt-4 min-h-0 flex-1 overflow-y-auto pr-1">
            {!webResult ? (
              <p className="py-10 text-center text-xs text-slate-500">
                Enter any public <code>https://</code> documentation or article URL to extract clean
                grounded text.
              </p>
            ) : (
              <div className="space-y-3">
                <div className="rounded-xl border border-amber-500/30 bg-amber-950/20 px-3.5 py-2 text-[11px] text-amber-200">
                  {webResult.untrusted_notice}
                </div>
                <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
                  <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-800 pb-2">
                    <div>
                      <div className="text-sm font-semibold text-white">{webResult.title}</div>
                      <div className="font-mono text-[10px] text-slate-400">{webResult.url}</div>
                    </div>
                    <span className="font-mono text-[10px] text-sky-300">
                      {webResult.char_count} chars
                      {webResult.saved_kg_entity_id ? ' · saved to KG' : ''}
                    </span>
                  </div>
                  <div className="mt-3 text-[13px] text-slate-200">
                    <MessageBody content={webResult.markdown} />
                  </div>
                </div>
              </div>
            )}
          </div>
        </div>
      )}

      {/* TAB 5: MCP Client Hub + GitHub Auto-Learn */}
      {subTab === 'mcp' && (
        <div className="flex min-h-0 flex-1 flex-col gap-4 overflow-y-auto pr-1">
          {/* Auto-Learn from GitHub bar */}
          <section className="glass-panel rounded-2xl p-5">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <h2 className="text-sm font-semibold text-white">
                  Auto-Learn AI MCP Servers from GitHub
                </h2>
                <p className="mt-0.5 text-xs text-slate-400">
                  Discovers top public MCP repositories, extracts README summaries into your catalog
                  &amp; Knowledge Graph. Never clones or executes code automatically.
                </p>
              </div>
              <span className="rounded-full border border-slate-700 bg-slate-900 px-2.5 py-0.5 font-mono text-[10px] text-sky-300">
                {mcpCatalog.count} learned
              </span>
            </div>

            <form onSubmit={handleLearnMcpsFromGithub} className="mt-3 flex flex-wrap gap-2">
              <input
                value={mcpQuery}
                onChange={(e) => setMcpQuery(e.target.value)}
                placeholder="topic:mcp-server (or: playwright, memory, postgres, android)"
                className="h-9 min-w-[240px] flex-1 rounded-lg border border-slate-700/80 bg-slate-900 px-3 font-mono text-xs text-slate-100 outline-none focus:border-sky-500"
              />
              <button
                type="submit"
                disabled={mcpLearning}
                className="inline-flex h-9 items-center gap-1.5 rounded-lg bg-sky-500 px-4 text-xs font-semibold text-slate-950 hover:bg-sky-400 disabled:opacity-45"
              >
                <Sparkles className="h-3.5 w-3.5" />
                {mcpLearning ? 'Learning from GitHub…' : 'Find & Learn MCPs'}
              </button>
            </form>

            {mcpLearnBanner && (
              <div className="mt-2.5 rounded-lg border border-emerald-500/35 bg-emerald-950/25 px-3 py-2 text-[11px] text-emerald-200">
                {mcpLearnBanner}
              </div>
            )}

            {mcpCatalog.categories.length > 0 && (
              <div className="mt-3 flex flex-wrap gap-1.5">
                {['all', ...mcpCatalog.categories].map((cat) => (
                  <button
                    key={cat}
                    type="button"
                    onClick={() => setMcpCatalogCategory(cat)}
                    className={`rounded-md px-2 py-0.5 font-mono text-[10px] capitalize transition ${
                      mcpCatalogCategory === cat
                        ? 'bg-sky-500/20 text-sky-200 ring-1 ring-sky-500/40'
                        : 'bg-slate-900 text-slate-400 hover:text-slate-200'
                    }`}
                  >
                    {cat}
                  </button>
                ))}
              </div>
            )}

            {mcpCatalog.entries.length > 0 && (
              <div className="mt-3 grid grid-cols-1 gap-2.5 md:grid-cols-2 xl:grid-cols-3">
                {mcpCatalog.entries.map((entry) => (
                  <div
                    key={entry.id}
                    className="flex flex-col justify-between rounded-xl border border-slate-800 bg-slate-900/65 p-3.5"
                  >
                    <div>
                      <div className="flex items-start justify-between gap-2">
                        <a
                          href={entry.html_url}
                          target="_blank"
                          rel="noreferrer"
                          className="truncate text-xs font-semibold text-white hover:text-sky-300"
                        >
                          {entry.repo_full_name}
                        </a>
                        <span className="shrink-0 font-mono text-[10px] text-amber-300">
                          {entry.stars.toLocaleString()}★
                        </span>
                      </div>
                      <div className="mt-1 flex flex-wrap items-center gap-1.5 font-mono text-[9px]">
                        <span className="rounded bg-slate-800 px-1.5 py-0.5 text-sky-300">
                          {entry.category}
                        </span>
                        {entry.language && (
                          <span className="rounded bg-slate-800 px-1.5 py-0.5 text-slate-400">
                            {entry.language}
                          </span>
                        )}
                        {entry.learned_into_kg && (
                          <span className="rounded bg-emerald-500/15 px-1.5 py-0.5 text-emerald-300">
                            in KG
                          </span>
                        )}
                      </div>
                      <p className="mt-2 line-clamp-2 text-[11px] text-slate-300">
                        {entry.description || entry.readme_summary || 'No description provided.'}
                      </p>
                    </div>
                    <div className="mt-3 flex items-center justify-between border-t border-slate-800 pt-2">
                      <span className="truncate font-mono text-[9px] text-slate-500">
                        {entry.suggested_command}
                      </span>
                      <button
                        type="button"
                        onClick={() => api.mcpRegisterCatalogEntry(entry.id).then(loadAll)}
                        className="rounded-md border border-slate-700 bg-slate-800 px-2 py-0.5 text-[10px] font-medium text-white hover:bg-slate-700"
                      >
                        Add (review)
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </section>

          <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
            <section className="glass-panel flex min-h-0 flex-col rounded-2xl p-5 lg:col-span-8">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <h2 className="text-sm font-semibold text-white">Connected MCP Servers</h2>
                <p className="mt-0.5 text-xs text-slate-400">
                  Standard Model Context Protocol tools with launcher allowlist &amp; confirmation.
                </p>
              </div>
              <span
                className={`rounded-full border px-2.5 py-0.5 font-mono text-[10px] ${
                  mcpInfo?.sdk.installed
                    ? 'border-emerald-500/40 bg-emerald-500/15 text-emerald-300'
                    : 'border-rose-500/40 bg-rose-950/35 text-rose-300'
                }`}
              >
                {mcpInfo?.sdk.installed
                  ? `mcp SDK ${mcpInfo.sdk.version}`
                  : 'mcp SDK missing'}
              </span>
            </div>

            <div className="mt-4 min-h-0 flex-1 space-y-2.5 overflow-y-auto pr-1">
              {(mcpInfo?.servers.length ?? 0) === 0 && (
                <p className="py-8 text-center text-xs text-slate-500">
                  No MCP servers configured yet. Add a local <code>stdio</code> server (e.g.{' '}
                  <code>npx -y @modelcontextprotocol/server-memory</code>) on the right.
                </p>
              )}
              {mcpInfo?.servers.map((srv) => (
                <div key={srv.id} className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div>
                      <div className="flex items-center gap-2">
                        <span className="text-xs font-semibold text-white">{srv.name}</span>
                        <span className="rounded bg-slate-800 px-1.5 py-0.5 font-mono text-[10px] text-sky-300">
                          {srv.transport}
                        </span>
                        <span className="rounded bg-slate-800 px-1.5 py-0.5 font-mono text-[10px] text-slate-400">
                          {srv.last_status} · {srv.last_tool_count} tool(s)
                        </span>
                      </div>
                      <div className="mt-1 font-mono text-[11px] text-slate-400">
                        {srv.command_or_url} {srv.args.join(' ')}
                      </div>
                    </div>
                    <div className="flex items-center gap-2">
                      <button
                        type="button"
                        onClick={() => handleDiscoverMcp(srv.id)}
                        className="rounded-lg bg-sky-500 px-3 py-1 text-[11px] font-semibold text-slate-950 hover:bg-sky-400"
                      >
                        Discover Tools
                      </button>
                      <button
                        type="button"
                        onClick={() => api.mcpDeleteServer(srv.id).then(loadAll)}
                        className="text-slate-500 hover:text-rose-300"
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                      </button>
                    </div>
                  </div>
                  {discoveredTools[srv.id] && (
                    <div className="mt-2.5 space-y-1 border-t border-slate-800 pt-2">
                      {discoveredTools[srv.id].map((t) => (
                        <div
                          key={t.name}
                          className="rounded bg-slate-950/70 px-2.5 py-1.5 text-[11px]"
                        >
                          <span className="font-mono text-sky-300">{t.name}</span>{' '}
                          <span className="text-slate-400">— {t.description || 'No description'}</span>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              ))}
            </div>
          </section>

          <aside className="glass-panel rounded-2xl p-5 lg:col-span-4">
            <h3 className="text-sm font-semibold text-white">Add MCP Server</h3>
            <form onSubmit={handleAddMcp} className="mt-3 space-y-2.5 text-xs">
              <input
                value={mcpName}
                onChange={(e) => setMcpName(e.target.value)}
                placeholder="Server name (e.g. memory)"
                className="h-9 w-full rounded-lg border border-slate-700/80 bg-slate-900 px-3 text-slate-100"
              />
              <select
                value={mcpTransport}
                onChange={(e) =>
                  setMcpTransport(e.target.value as 'stdio' | 'streamable_http')
                }
                className="h-9 w-full rounded-lg border border-slate-700/80 bg-slate-900 px-2.5 text-slate-200"
              >
                <option value="stdio">stdio (local process)</option>
                <option value="streamable_http">streamable_http (public URL)</option>
              </select>
              <input
                value={mcpTarget}
                onChange={(e) => setMcpTarget(e.target.value)}
                placeholder={mcpTransport === 'stdio' ? 'npx / uvx / python' : 'https://...'}
                className="h-9 w-full rounded-lg border border-slate-700/80 bg-slate-900 px-3 font-mono text-slate-100"
              />
              {mcpTransport === 'stdio' && (
                <input
                  value={mcpArgs}
                  onChange={(e) => setMcpArgs(e.target.value)}
                  placeholder="-y @modelcontextprotocol/server-memory"
                  className="h-9 w-full rounded-lg border border-slate-700/80 bg-slate-900 px-3 font-mono text-slate-100"
                />
              )}
              <button
                type="submit"
                disabled={!mcpName.trim() || !mcpTarget.trim()}
                className="w-full rounded-xl bg-sky-500 py-2 text-xs font-semibold text-slate-950 hover:bg-sky-400 disabled:opacity-40"
              >
                Add Server
              </button>
              <p className="text-[10px] text-slate-500">
                Allowed stdio launchers:{' '}
                {(mcpInfo?.allowed_stdio_commands ?? []).join(', ')}
              </p>
            </form>
          </aside>
          </div>
        </div>
      )}
    </div>
  );
}
