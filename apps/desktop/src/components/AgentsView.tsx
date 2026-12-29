import { useCallback, useEffect, useState } from 'react';
import { Bot, Play, RefreshCw } from 'lucide-react';
import { api } from '../lib/api';
import type { AgentDescriptor, AgentRunRecord, AgentRunResult } from '../types';

export function AgentsView() {
  const [agents, setAgents] = useState<AgentDescriptor[]>([]);
  const [runs, setRuns] = useState<AgentRunRecord[]>([]);
  const [selectedAgent, setSelectedAgent] = useState('master');
  const [prompt, setPrompt] = useState('');
  const [running, setRunning] = useState(false);
  const [lastResult, setLastResult] = useState<AgentRunResult | null>(null);
  const [error, setError] = useState<string | null>(null);

  const loadAll = useCallback(async () => {
    setError(null);
    try {
      const [aRes, rRes] = await Promise.all([api.listAgents(), api.listAgentRuns(20)]);
      setAgents(aRes.agents);
      setRuns(rRes.runs);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to load agents.');
    }
  }, []);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  const handleRun = async () => {
    if (!prompt.trim()) return;
    setRunning(true);
    setError(null);
    try {
      const res = await api.runAgent(selectedAgent, prompt.trim());
      setLastResult(res);
      loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Agent run failed.');
    } finally {
      setRunning(false);
    }
  };

  return (
    <div className="grid h-full grid-cols-1 gap-4 lg:grid-cols-12">
      <div className="glass-panel flex min-h-0 flex-col rounded-2xl p-5 lg:col-span-5">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2">
            <Bot className="h-4 w-4 text-cyan-300" />
            <h2 className="text-sm font-semibold tracking-tight text-white">
              12-Agent Coordinator
            </h2>
          </div>
          <button
            type="button"
            onClick={loadAll}
            className="rounded-lg border border-slate-700/80 p-1.5 text-cyan-300 hover:bg-cyan-500/15"
            title="Refresh"
          >
            <RefreshCw className="h-3.5 w-3.5" />
          </button>
        </div>

        <div className="mt-4 flex-1 space-y-2 overflow-y-auto pr-1">
          {agents.map((a) => (
            <button
              key={a.name}
              type="button"
              onClick={() => setSelectedAgent(a.name)}
              className={`w-full rounded-xl border p-3 text-left transition ${
                selectedAgent === a.name
                  ? 'border-cyan-400 bg-cyan-500/15'
                  : 'border-slate-800/80 bg-slate-900/65 hover:border-cyan-400/35'
              }`}
            >
              <div className="flex items-center justify-between gap-2">
                <span className="font-mono text-xs font-semibold text-cyan-200">{a.role}</span>
                <span className="rounded-full bg-slate-800 px-2 py-0.5 font-mono text-[9px] uppercase text-slate-300">
                  {a.timeout_seconds}s max
                </span>
              </div>
              <p className="mt-1 text-[11px] text-slate-400">{a.description}</p>
            </button>
          ))}
        </div>
      </div>

      <div className="glass-panel flex min-h-0 flex-col rounded-2xl p-5 lg:col-span-7">
        <h2 className="text-sm font-semibold tracking-tight text-white">
          Run Agent: <span className="font-mono text-sky-300">{selectedAgent}</span>
        </h2>
        <p className="mt-1 text-xs text-slate-400">
          {selectedAgent === 'data_analysis'
            ? 'Paste CSV, JSON array, or numeric text to compute safe stats (zero eval/exec).'
            : 'Guards active: cycle detection, depth limit (4), dedup cooldown, and timeouts.'}
        </p>

        <textarea
          value={prompt}
          onChange={(e) => setPrompt(e.target.value)}
          rows={3}
          placeholder={
            selectedAgent === 'data_analysis'
              ? 'name,score\nAsha,92\nRavi,85\nKiran,96'
              : 'Enter task or prompt for the selected agent...'
          }
          className="mt-3 w-full rounded-xl border border-slate-700/80 bg-slate-900/90 p-3 font-mono text-xs text-slate-100 placeholder-slate-500 outline-none focus:border-sky-500"
        />

        <div className="mt-2.5 flex justify-end">
          <button
            type="button"
            disabled={running || !prompt.trim()}
            onClick={handleRun}
            className="inline-flex items-center gap-2 rounded-lg bg-sky-500 px-4 py-2 text-xs font-semibold text-slate-950 transition hover:bg-sky-400 disabled:opacity-40"
          >
            <Play className="h-3.5 w-3.5" /> {running ? 'Running...' : `Run ${selectedAgent}`}
          </button>
        </div>

        {error && (
          <p className="mt-3 rounded-lg border border-rose-500/40 bg-rose-950/40 px-3 py-2 text-xs text-rose-200">
            {error}
          </p>
        )}

        {lastResult && (
          <div className="mt-3 rounded-xl border border-slate-700/80 bg-slate-950/90 p-3">
            <div className="flex items-center justify-between font-mono text-[11px]">
              <span className="text-cyan-200">{lastResult.summary}</span>
              <span
                className={`rounded px-1.5 py-0.5 text-[10px] uppercase ${
                  lastResult.status === 'ok'
                    ? 'bg-emerald-500/15 text-emerald-300'
                    : 'bg-rose-500/15 text-rose-300'
                }`}
              >
                {lastResult.status}
              </span>
            </div>
            <pre className="mt-2 max-h-36 overflow-auto font-mono text-[10px] text-slate-300">
              {JSON.stringify(lastResult.data, null, 2)}
            </pre>
          </div>
        )}

        <h3 className="mt-4 font-mono text-[11px] uppercase tracking-wider text-slate-400">
          Recent Execution Trace
        </h3>
        <div className="mt-2 flex-1 space-y-2 overflow-y-auto pr-1">
          {runs.length === 0 && (
            <p className="text-xs text-slate-500">No agent runs recorded yet.</p>
          )}
          {runs.map((r) => (
            <div
              key={r.run_id}
              className="flex items-start justify-between gap-3 rounded-lg border border-slate-800 bg-slate-900/65 px-3 py-2 text-[11px]"
            >
              <div>
                <div className="font-mono text-cyan-200">
                  {r.delegation_chain || r.agent_name}{' '}
                  <span className="text-slate-500">• {r.duration_ms}ms</span>
                </div>
                <div className="mt-0.5 text-slate-400">{r.summary}</div>
              </div>
              <span
                className={`shrink-0 rounded px-1.5 py-0.5 font-mono text-[10px] uppercase ${
                  r.status === 'ok'
                    ? 'bg-emerald-500/15 text-emerald-300'
                    : 'bg-rose-500/15 text-rose-300'
                }`}
              >
                {r.status}
              </span>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
