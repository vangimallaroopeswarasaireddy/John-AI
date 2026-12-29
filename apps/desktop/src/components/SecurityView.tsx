import { useCallback, useEffect, useState } from 'react';
import {
  Activity,
  AppWindow,
  FolderSearch,
  Globe,
  NotebookPen,
  Play,
  RefreshCw,
  ShieldAlert,
} from 'lucide-react';
import { api } from '../lib/api';
import type { AuditLogEntry, SystemStatus, ToolInfo } from '../types';

export function SecurityView() {
  const [tools, setTools] = useState<ToolInfo[]>([]);
  const [emergencyStop, setEmergencyStop] = useState(false);
  const [logs, setLogs] = useState<AuditLogEntry[]>([]);
  const [status, setStatus] = useState<SystemStatus | null>(null);
  const [toolOutput, setToolOutput] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const [approvedSites, setApprovedSites] = useState<string[]>(['github', 'google', 'youtube', 'docs']);
  const [selectedSite, setSelectedSite] = useState('github');
  const [approvedApps, setApprovedApps] = useState<string[]>([
    'notepad',
    'calculator',
    'explorer',
    'vscode',
    'terminal',
    'chrome',
    'edge',
  ]);
  const [selectedApp, setSelectedApp] = useState('notepad');
  const [searchQuery, setSearchQuery] = useState('');
  const [noteTitle, setNoteTitle] = useState('');
  const [noteContent, setNoteContent] = useState('');
  const [runningTool, setRunningTool] = useState<string | null>(null);

  const loadAll = useCallback(async () => {
    setError(null);
    try {
      const [toolRes, l, s] = await Promise.all([
        api.listTools(),
        api.auditLogs(25),
        api.systemStatus(),
      ]);
      setTools(toolRes.tools);
      setEmergencyStop(toolRes.emergency_stop_active);
      setLogs(l);
      setStatus(s);

      if (!toolRes.emergency_stop_active) {
        try {
          const [sitesRes, appsRes] = await Promise.all([
            api.executeTool('browser.approved_sites'),
            api.executeTool('apps.approved_list'),
          ]);
          const siteKeys = Object.keys(
            (sitesRes.result.approved_sites as Record<string, string>) || {}
          );
          if (siteKeys.length > 0) setApprovedSites(siteKeys);
          const appKeys = (appsRes.result.approved_apps as string[]) || [];
          if (appKeys.length > 0) setApprovedApps(appKeys);
        } catch {
          // keep fallback keys if emergency stop activates mid-flight
        }
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not load security telemetry.');
    }
  }, []);

  const toggleEmergencyStop = async () => {
    try {
      const res = await api.setEmergencyStop(!emergencyStop);
      setEmergencyStop(res.emergency_stop_active);
      loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not toggle emergency stop.');
    }
  };

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  const runTool = async (name: string, params: Record<string, unknown> = {}) => {
    setError(null);
    setRunningTool(name);
    try {
      const res = await api.executeTool(name, params);
      setToolOutput(JSON.stringify(res.result, null, 2));
      if (name === 'notes.create') {
        setNoteTitle('');
        setNoteContent('');
      }
      loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : `Tool '${name}' execution failed.`);
    } finally {
      setRunningTool(null);
    }
  };

  const renderToolControl = (tool: ToolInfo) => {
    if (!tool.enabled) {
      return (
        <span className="mt-2 inline-block rounded-md border border-slate-700 bg-slate-900/70 px-2 py-0.5 font-mono text-[10px] uppercase text-slate-400">
          Policy Disabled
        </span>
      );
    }
    const disabled = emergencyStop || runningTool === tool.name;

    if (tool.name === 'system.status') {
      return (
        <button
          type="button"
          disabled={disabled}
          onClick={() => runTool('system.status')}
          className="mt-2.5 inline-flex items-center gap-1.5 rounded-lg bg-cyan-500/20 px-2.5 py-1 text-[11px] font-medium text-cyan-200 ring-1 ring-cyan-400/35 hover:bg-cyan-500/30 disabled:opacity-45"
        >
          <Play className="h-3 w-3" /> Run Diagnostic
        </button>
      );
    }

    if (tool.name === 'browser.open_approved') {
      return (
        <div className="mt-2.5 flex items-center gap-2">
          <select
            value={selectedSite}
            onChange={(e) => setSelectedSite(e.target.value)}
            className="rounded-lg border border-slate-700/80 bg-slate-900/90 px-2.5 py-1 font-mono text-[11px] text-slate-100 outline-none focus:border-sky-500"
          >
            {approvedSites.map((site) => (
              <option key={site} value={site}>
                {site}
              </option>
            ))}
          </select>
          <button
            type="button"
            disabled={disabled}
            onClick={() => runTool('browser.open_approved', { site: selectedSite })}
            className="inline-flex items-center gap-1.5 rounded-lg bg-sky-500/20 px-2.5 py-1 text-[11px] font-medium text-sky-200 ring-1 ring-sky-400/35 hover:bg-sky-500/30 disabled:opacity-45"
          >
            <Globe className="h-3 w-3" /> Open Site
          </button>
        </div>
      );
    }

    if (tool.name === 'apps.open_approved') {
      return (
        <div className="mt-2.5 flex items-center gap-2">
          <select
            value={selectedApp}
            onChange={(e) => setSelectedApp(e.target.value)}
            className="rounded-lg border border-slate-700/80 bg-slate-900/90 px-2.5 py-1 font-mono text-[11px] text-slate-100 outline-none focus:border-sky-500"
          >
            {approvedApps.map((appKey) => (
              <option key={appKey} value={appKey}>
                {appKey}
              </option>
            ))}
          </select>
          <button
            type="button"
            disabled={disabled}
            onClick={() => runTool('apps.open_approved', { app: selectedApp })}
            className="inline-flex items-center gap-1.5 rounded-lg bg-sky-500/20 px-2.5 py-1 text-[11px] font-medium text-sky-200 ring-1 ring-sky-400/35 hover:bg-sky-500/30 disabled:opacity-45"
          >
            <AppWindow className="h-3 w-3" /> Launch App
          </button>
        </div>
      );
    }

    if (tool.name === 'files.search_approved') {
      return (
        <div className="mt-2.5 flex items-center gap-2">
          <input
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            placeholder="filename keyword (e.g. .md)"
            className="flex-1 rounded-lg border border-slate-700/80 bg-slate-900/90 px-2.5 py-1 text-[11px] text-slate-100 placeholder-slate-500 outline-none focus:border-sky-500"
          />
          <button
            type="button"
            disabled={disabled || !searchQuery.trim()}
            onClick={() => runTool('files.search_approved', { query: searchQuery.trim() })}
            className="inline-flex items-center gap-1.5 rounded-lg bg-cyan-500/20 px-2.5 py-1 text-[11px] font-medium text-cyan-200 ring-1 ring-cyan-400/35 hover:bg-cyan-500/30 disabled:opacity-45"
          >
            <FolderSearch className="h-3 w-3" /> Search
          </button>
        </div>
      );
    }

    if (tool.name === 'notes.create') {
      return (
        <div className="mt-2.5 space-y-2">
          <input
            value={noteTitle}
            onChange={(e) => setNoteTitle(e.target.value)}
            placeholder="Note title"
            className="w-full rounded-lg border border-slate-700/80 bg-slate-900/90 px-2.5 py-1 text-[11px] text-slate-100 placeholder-slate-500 outline-none focus:border-sky-500"
          />
          <div className="flex gap-2">
            <input
              value={noteContent}
              onChange={(e) => setNoteContent(e.target.value)}
              placeholder="Note content..."
              className="flex-1 rounded-lg border border-slate-700/80 bg-slate-900/90 px-2.5 py-1 text-[11px] text-slate-100 placeholder-slate-500 outline-none focus:border-sky-500"
            />
            <button
              type="button"
              disabled={disabled || !noteTitle.trim()}
              onClick={() =>
                runTool('notes.create', { title: noteTitle.trim(), content: noteContent })
              }
              className="inline-flex shrink-0 items-center gap-1.5 rounded-lg bg-sky-500/20 px-2.5 py-1 text-[11px] font-medium text-sky-200 ring-1 ring-sky-400/35 hover:bg-sky-500/30 disabled:opacity-45"
            >
              <NotebookPen className="h-3 w-3" /> Save Note
            </button>
          </div>
        </div>
      );
    }

    if (tool.name === 'notes.list') {
      return (
        <button
          type="button"
          disabled={disabled}
          onClick={() => runTool('notes.list')}
          className="mt-2.5 inline-flex items-center gap-1.5 rounded-lg bg-cyan-500/20 px-2.5 py-1 text-[11px] font-medium text-cyan-200 ring-1 ring-cyan-400/35 hover:bg-cyan-500/30 disabled:opacity-45"
        >
          <Play className="h-3 w-3" /> List Notes
        </button>
      );
    }

    return null;
  };

  return (
    <div className="grid h-full grid-cols-1 gap-4 lg:grid-cols-2">
      <div className="glass-panel flex min-h-0 flex-col rounded-2xl p-5">
        <div className="flex items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <ShieldAlert className="h-4 w-4 text-cyan-300" />
            <h2 className="text-sm font-semibold tracking-tight text-white">
              PERMISSION-CONTROLLED TOOLS
            </h2>
          </div>
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={toggleEmergencyStop}
              className={`rounded-lg border px-2.5 py-1 text-[10px] font-bold uppercase tracking-wider transition ${
                emergencyStop
                  ? 'border-emerald-400/50 bg-emerald-500/20 text-emerald-200'
                  : 'border-rose-500/50 bg-rose-950/60 text-rose-200 hover:bg-rose-500/30'
              }`}
            >
              {emergencyStop ? 'Reset Stop' : 'Emergency Stop'}
            </button>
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

        <div className="mt-4 flex-1 space-y-2.5 overflow-y-auto pr-1">
          {tools.map((tool) => (
            <div
              key={tool.name}
              className="rounded-xl border border-slate-800/80 bg-slate-900/65 p-3.5"
            >
              <div className="flex items-center justify-between gap-2">
                <span className="font-mono text-xs font-semibold text-cyan-200">{tool.name}</span>
                <span
                  className={`rounded-full px-2 py-0.5 font-mono text-[10px] uppercase ${
                    tool.risk_level === 'read_only'
                      ? 'bg-emerald-500/15 text-emerald-300'
                      : tool.risk_level === 'safe_action'
                      ? 'bg-sky-500/15 text-sky-300'
                      : 'bg-amber-500/15 text-amber-300'
                  }`}
                >
                  {tool.risk_level.replace('_', ' ')}
                </span>
              </div>
              <p className="mt-1 text-xs text-slate-400">{tool.description}</p>
              {renderToolControl(tool)}
            </div>
          ))}
        </div>

        {toolOutput && (
          <pre className="mt-3 max-h-36 overflow-auto rounded-xl border border-slate-800/80 bg-slate-950/90 p-3 font-mono text-[11px] text-cyan-200">
            {toolOutput}
          </pre>
        )}
        {error && (
          <p className="mt-3 rounded-lg border border-rose-500/40 bg-rose-950/40 px-3 py-2 text-xs text-rose-200">
            {error}
          </p>
        )}
      </div>

      <div className="glass-panel flex min-h-0 flex-col rounded-2xl p-5">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2">
            <Activity className="h-4 w-4 text-cyan-300" />
            <h2 className="text-sm font-semibold tracking-tight text-white">
              HOST TELEMETRY &amp; AUDIT LOG
            </h2>
          </div>
          {status?.windows_agent && (
            <span
              className={`rounded-full border px-2.5 py-0.5 font-mono text-[10px] uppercase ${
                status.windows_agent.status === 'online'
                  ? 'border-emerald-400/40 bg-emerald-500/15 text-emerald-300'
                  : 'border-slate-700/80 bg-cyan-950/40 text-cyan-300'
              }`}
            >
              Agent: {status.windows_agent.status}
            </span>
          )}
        </div>

        {status && (
          <div className="mt-4 grid grid-cols-2 gap-2.5 text-xs">
            <div className="rounded-xl border border-slate-800/80 bg-slate-900/65 p-3">
              <div className="text-[10px] uppercase tracking-wider text-slate-400">Platform</div>
              <div className="mt-1 font-mono text-cyan-200">{status.platform}</div>
            </div>
            <div className="rounded-xl border border-slate-800/80 bg-slate-900/65 p-3">
              <div className="text-[10px] uppercase tracking-wider text-slate-400">CPU Cores</div>
              <div className="mt-1 font-mono text-cyan-200">
                {status.cpu_count}
                {typeof status.cpu_percent === 'number' ? ` (${status.cpu_percent}%)` : ''}
              </div>
            </div>
            <div className="rounded-xl border border-slate-800/80 bg-slate-900/65 p-3">
              <div className="text-[10px] uppercase tracking-wider text-slate-400">Hostname</div>
              <div className="mt-1 font-mono text-cyan-200">{status.hostname}</div>
            </div>
            <div className="rounded-xl border border-slate-800/80 bg-slate-900/65 p-3">
              <div className="text-[10px] uppercase tracking-wider text-slate-400">RAM / Uptime</div>
              <div className="mt-1 font-mono text-cyan-200">
                {typeof status.ram_percent === 'number'
                  ? `${status.ram_percent}% RAM`
                  : `${Math.round(status.uptime_seconds)}s up`}
              </div>
            </div>
          </div>
        )}

        <h3 className="mt-5 font-mono text-[11px] uppercase tracking-wider text-slate-400">
          Recent Security Events
        </h3>
        <div className="mt-2 flex-1 space-y-2 overflow-y-auto pr-1">
          {logs.length === 0 && (
            <p className="text-xs text-slate-500">No audit events recorded yet.</p>
          )}
          {logs.map((entry) => (
            <div
              key={entry.id}
              className="flex items-start justify-between gap-3 rounded-lg border border-slate-800 bg-slate-900/65 px-3 py-2 text-[11px]"
            >
              <div>
                <div className="font-mono text-cyan-200">
                  {entry.event_type}.{entry.action}{' '}
                  <span className="text-slate-500">({entry.resource})</span>
                </div>
                {entry.details && <div className="mt-0.5 text-slate-400">{entry.details}</div>}
              </div>
              <span
                className={`shrink-0 rounded px-1.5 py-0.5 font-mono text-[10px] uppercase ${
                  entry.status === 'success' || entry.status === 'allowed'
                    ? 'bg-emerald-500/15 text-emerald-300'
                    : 'bg-rose-500/15 text-rose-300'
                }`}
              >
                {entry.status}
              </span>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
