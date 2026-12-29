import { useEffect, useState } from 'react';
import { Check, Loader2, LogOut, Mic, PlugZap, Server, Volume2 } from 'lucide-react';
import { api, getApiBaseUrl, setApiBaseUrl } from '../lib/api';
import { getAudioInputDevices, getAvailableVoices } from '../lib/voice';
import type { AIProviderId, ProviderInfo, ProviderTestResult, UserProfile } from '../types';

interface SettingsViewProps {
  user: UserProfile;
  providers: ProviderInfo[];
  selectedProvider: AIProviderId;
  selectedModel: string;
  autoSpeak: boolean;
  voiceURI: string;
  micId: string;
  onChangeProvider: (id: AIProviderId, model: string) => void;
  onChangeAutoSpeak: (val: boolean) => void;
  onChangeVoiceURI: (uri: string) => void;
  onChangeMicId: (id: string) => void;
  onLogout: () => void;
  onReconnect: () => void;
}

export function SettingsView({
  user,
  providers,
  selectedProvider,
  selectedModel,
  autoSpeak,
  voiceURI,
  micId,
  onChangeProvider,
  onChangeAutoSpeak,
  onChangeVoiceURI,
  onChangeMicId,
  onLogout,
  onReconnect,
}: SettingsViewProps) {
  const [backendUrl, setBackendUrl] = useState(getApiBaseUrl());
  const [voices, setVoices] = useState<SpeechSynthesisVoice[]>([]);
  const [mics, setMics] = useState<MediaDeviceInfo[]>([]);
  const [savedNotice, setSavedNotice] = useState(false);
  const [testingId, setTestingId] = useState<string | null>(null);
  const [togglingId, setTogglingId] = useState<string | null>(null);
  const [testResults, setTestResults] = useState<Record<string, ProviderTestResult>>({});

  const handleToggleProvider = async (provider: ProviderInfo) => {
    setTogglingId(provider.id);
    const nextEnabled = provider.enabled === false;
    try {
      await api.toggleProvider(provider.id, nextEnabled);
      setTestResults((prev) => {
        const copy = { ...prev };
        delete copy[provider.id];
        return copy;
      });
      onReconnect();
    } catch (err) {
      setTestResults((prev) => ({
        ...prev,
        [provider.id]: {
          provider: provider.id,
          model: provider.default_model,
          ok: false,
          status: 'error',
          latency_ms: 0,
          message: err instanceof Error ? err.message : 'Could not update provider state.',
        },
      }));
    } finally {
      setTogglingId(null);
    }
  };

  const handleTestProvider = async (provider: ProviderInfo) => {
    setTestingId(provider.id);
    const modelToTest =
      provider.id === selectedProvider ? selectedModel : provider.default_model;
    try {
      const res = await api.testProvider(provider.id, modelToTest);
      setTestResults((prev) => ({ ...prev, [provider.id]: res }));
    } catch (err) {
      setTestResults((prev) => ({
        ...prev,
        [provider.id]: {
          provider: provider.id,
          model: modelToTest,
          ok: false,
          status: 'error',
          latency_ms: 0,
          message: err instanceof Error ? err.message : 'Test request failed.',
        },
      }));
    } finally {
      setTestingId(null);
    }
  };

  useEffect(() => {
    setVoices(getAvailableVoices());
    getAudioInputDevices().then(setMics);
  }, []);

  const activeInfo = providers.find((p) => p.id === selectedProvider);

  const handleSaveBackend = () => {
    setApiBaseUrl(backendUrl);
    setSavedNotice(true);
    onReconnect();
    setTimeout(() => setSavedNotice(false), 2000);
  };

  return (
    <div className="grid h-full grid-cols-1 gap-4 overflow-y-auto lg:grid-cols-2">
      <div className="glass-panel rounded-2xl p-5 space-y-5">
        <div>
          <h2 className="text-sm font-semibold tracking-tight text-white">
            AI PROVIDER &amp; MODEL
          </h2>
          <p className="mt-1 text-xs text-slate-400">
            API keys remain securely on the backend server. Select which configured provider JOHN uses.
          </p>
        </div>

        <div className="space-y-2.5">
          {providers.map((p) => {
            const result = testResults[p.id];
            const isTesting = testingId === p.id;
            const isEnabled = p.enabled !== false;
            const isVerifiedConnected = result?.ok === true;
            const badgeText = !isEnabled
              ? 'Disabled'
              : isVerifiedConnected
              ? 'Connected'
              : p.key_format_valid === false
              ? 'Invalid Key'
              : p.configured
              ? 'Not Tested'
              : 'Key Missing';
            const badgeClass = !isEnabled
              ? 'bg-slate-700/40 text-slate-300'
              : isVerifiedConnected
              ? 'bg-emerald-500/20 text-emerald-300'
              : p.key_format_valid === false
              ? 'bg-rose-500/20 text-rose-300'
              : p.configured
              ? 'bg-cyan-500/15 text-cyan-200'
              : 'bg-amber-500/15 text-amber-300';

            return (
              <div
                key={p.id}
                className={`rounded-xl border p-3.5 transition ${
                  selectedProvider === p.id
                    ? 'border-cyan-400 bg-cyan-500/15'
                    : 'border-slate-800/80 bg-slate-900/65 hover:border-cyan-400/35'
                } ${!isEnabled ? 'opacity-70' : ''}`}
              >
                <div className="flex items-start justify-between gap-2">
                  <button
                    type="button"
                    disabled={!isEnabled}
                    onClick={() => onChangeProvider(p.id, p.default_model)}
                    className="flex-1 text-left disabled:cursor-not-allowed"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-sm font-semibold text-slate-100">{p.name}</span>
                      <span className={`rounded-full px-2 py-0.5 font-mono text-[10px] uppercase ${badgeClass}`}>
                        {badgeText}
                      </span>
                    </div>
                    <p className="mt-1 text-xs text-slate-400">{p.description}</p>
                    {p.env_var_name && (
                      <div className="mt-1.5 flex flex-wrap items-center gap-x-3 gap-y-0.5 font-mono text-[10px] text-slate-500">
                        <span>ENV: {p.env_var_name}</span>
                        <span>Source: {p.key_source || 'unknown'}</span>
                        {p.auth_header && <span>Auth: {p.auth_header}</span>}
                      </div>
                    )}
                  </button>
                </div>

                {p.env_overrides_dotenv && (
                  <p className="mt-2 rounded-lg border border-amber-500/35 bg-amber-950/30 px-2.5 py-1.5 text-[10px] text-amber-200">
                    Windows environment variable {p.env_var_name} is overriding your .env value.
                  </p>
                )}

                {p.key_format_valid === false && p.format_issue && !result && (
                  <p className="mt-2 rounded-lg border border-rose-500/35 bg-rose-950/30 px-2.5 py-1.5 text-[11px] text-rose-200">
                    {p.format_issue}
                  </p>
                )}

                <div className="mt-2.5 flex items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <button
                      type="button"
                      disabled={isTesting || !isEnabled}
                      onClick={() => handleTestProvider(p)}
                      className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700/80 bg-slate-900/80 px-2.5 py-1 text-[11px] font-medium text-cyan-200 hover:bg-cyan-500/20 disabled:opacity-50"
                    >
                      {isTesting ? (
                        <Loader2 className="h-3 w-3 animate-spin" />
                      ) : (
                        <PlugZap className="h-3 w-3" />
                      )}
                      {isTesting ? 'Testing...' : 'Test Connection'}
                    </button>
                    {p.id !== 'local_status' && (
                      <button
                        type="button"
                        disabled={togglingId === p.id}
                        onClick={() => handleToggleProvider(p)}
                        className={`rounded-lg border px-2 py-1 text-[10px] font-semibold uppercase tracking-wider transition disabled:opacity-50 ${
                          isEnabled
                            ? 'border-slate-600 bg-slate-900/70 text-slate-300 hover:border-rose-400/50 hover:text-rose-200'
                            : 'border-emerald-500/40 bg-emerald-950/40 text-emerald-200 hover:bg-emerald-500/20'
                        }`}
                      >
                        {isEnabled ? 'Disable' : 'Enable'}
                      </button>
                    )}
                  </div>
                  {result && (
                    <span
                      className={`font-mono text-[10px] ${
                        result.ok ? 'text-emerald-300' : 'text-rose-300'
                      }`}
                    >
                      {result.ok ? `OK • ${result.latency_ms}ms` : result.status.toUpperCase()}
                    </span>
                  )}
                </div>

                {result && (
                  <p
                    className={`mt-2 rounded-lg border px-2.5 py-1.5 text-[11px] ${
                      result.ok
                        ? 'border-emerald-500/25 bg-emerald-950/30 text-emerald-200'
                        : 'border-rose-500/30 bg-rose-950/30 text-rose-200'
                    }`}
                  >
                    {result.message}
                  </p>
                )}
              </div>
            );
          })}
        </div>

        {activeInfo && (
          <div>
            <label className="mb-1 block text-xs text-slate-300">Model</label>
            <select
              value={selectedModel}
              onChange={(e) => onChangeProvider(selectedProvider, e.target.value)}
              className="w-full rounded-lg border border-slate-700/80 bg-slate-900/90 px-3 py-2 text-sm text-slate-100 outline-none focus:border-sky-500"
            >
              {activeInfo.models.map((m) => (
                <option key={m} value={m}>
                  {m}
                </option>
              ))}
            </select>
          </div>
        )}
      </div>

      <div className="space-y-4">
        <div className="glass-panel rounded-2xl p-5 space-y-4">
          <div className="flex items-center gap-2">
            <Volume2 className="h-4 w-4 text-cyan-300" />
            <h2 className="text-sm font-semibold tracking-tight text-white">
              VOICE INTELLIGENCE
            </h2>
          </div>

          <label className="flex items-center justify-between rounded-xl border border-slate-800/80 bg-slate-900/65 p-3 cursor-pointer">
            <div>
              <div className="text-xs font-medium text-slate-100">Auto-speak JOHN responses</div>
              <div className="text-[11px] text-slate-400">
                Read incoming assistant replies aloud automatically.
              </div>
            </div>
            <input
              type="checkbox"
              checked={autoSpeak}
              onChange={(e) => onChangeAutoSpeak(e.target.checked)}
              className="h-4 w-4 accent-sky-400"
            />
          </label>

          <div>
            <label className="mb-1 block text-xs text-slate-300">Synthesis Voice</label>
            <select
              value={voiceURI}
              onChange={(e) => onChangeVoiceURI(e.target.value)}
              className="w-full rounded-lg border border-slate-700/80 bg-slate-900/90 px-3 py-2 text-sm text-slate-100 outline-none"
            >
              <option value="">System Default Voice</option>
              {voices.map((v) => (
                <option key={v.voiceURI} value={v.voiceURI}>
                  {v.name} ({v.lang})
                </option>
              ))}
            </select>
          </div>

          <div>
            <label className="mb-1 flex items-center gap-1.5 text-xs text-slate-300">
              <Mic className="h-3.5 w-3.5 text-cyan-300" /> Microphone Input
            </label>
            <select
              value={micId}
              onChange={(e) => onChangeMicId(e.target.value)}
              className="w-full rounded-lg border border-slate-700/80 bg-slate-900/90 px-3 py-2 text-sm text-slate-100 outline-none"
            >
              <option value="">Default Microphone</option>
              {mics.map((m, idx) => (
                <option key={m.deviceId || idx} value={m.deviceId}>
                  {m.label || `Microphone ${idx + 1}`}
                </option>
              ))}
            </select>
          </div>
        </div>

        <div className="glass-panel rounded-2xl p-5 space-y-4">
          <div className="flex items-center gap-2">
            <Server className="h-4 w-4 text-cyan-300" />
            <h2 className="text-sm font-semibold tracking-tight text-white">
              BACKEND &amp; ACCOUNT
            </h2>
          </div>

          <div>
            <label className="mb-1 block text-xs text-slate-300">FastAPI Backend URL</label>
            <div className="flex gap-2">
              <input
                value={backendUrl}
                onChange={(e) => setBackendUrl(e.target.value)}
                className="flex-1 rounded-lg border border-slate-700/80 bg-slate-900/90 px-3 py-2 font-mono text-xs text-slate-100 outline-none focus:border-sky-500"
              />
              <button
                type="button"
                onClick={handleSaveBackend}
                className="flex items-center gap-1.5 rounded-lg bg-cyan-500/20 px-3.5 py-2 text-xs font-semibold text-cyan-200 ring-1 ring-cyan-400/35 hover:bg-cyan-500/30"
              >
                <Check className="h-3.5 w-3.5" /> {savedNotice ? 'Saved' : 'Apply'}
              </button>
            </div>
          </div>

          <div className="flex items-center justify-between rounded-xl border border-slate-800/80 bg-slate-900/65 p-3">
            <div>
              <div className="text-xs font-semibold text-slate-100">{user.full_name}</div>
              <div className="font-mono text-[11px] text-slate-400">{user.email}</div>
            </div>
            <button
              type="button"
              onClick={onLogout}
              className="flex items-center gap-1.5 rounded-lg border border-rose-500/35 bg-rose-950/40 px-3 py-1.5 text-xs text-rose-200 hover:bg-rose-500/25"
            >
              <LogOut className="h-3.5 w-3.5" /> Sign Out
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
