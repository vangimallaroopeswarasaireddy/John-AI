import { FormEvent, useCallback, useEffect, useRef, useState } from 'react';
import { AnimatePresence, motion } from 'framer-motion';
import {
  Bot,
  Brain,
  CheckSquare,
  Cpu,
  MessageSquarePlus,
  MessagesSquare,
  Mic,
  MicOff,
  Monitor,
  Network,
  Paperclip,
  Send,
  Settings,
  Shield,
  Square,
  Trash2,
  Volume2,
  VolumeX,
  X,
} from 'lucide-react';
import { AgentChatView } from './components/AgentChatView';
import { AgentsView } from './components/AgentsView';
import { AuthGate } from './components/AuthGate';
import { IntelligenceView } from './components/IntelligenceView';
import { JohnCore } from './components/JohnCore';
import { MemoryView } from './components/MemoryView';
import { MessageBody } from './components/MessageBody';
import { PcAgentView } from './components/PcAgentView';
import { SecurityView } from './components/SecurityView';
import { SettingsView } from './components/SettingsView';
import { TasksView } from './components/TasksView';
import { VoiceView } from './components/VoiceView';
import { Waveform } from './components/Waveform';
import { api, getStoredTokens } from './lib/api';
import { speakText, startRecognition, stopSpeaking } from './lib/voice';
import type {
  ActiveTab,
  AIModeId,
  AIModeSpec,
  AIProviderId,
  AssistantState,
  ChatMessage,
  ConversationSummary,
  HealthInfo,
  LanguagePref,
  ProviderInfo,
  SystemStatus,
  UserProfile,
} from './types';

export function App() {
  const [user, setUser] = useState<UserProfile | null>(null);
  const [booting, setBooting] = useState(true);
  const [health, setHealth] = useState<HealthInfo | null>(null);
  const [providers, setProviders] = useState<ProviderInfo[]>([]);
  const [selectedProvider, setSelectedProvider] = useState<AIProviderId>('local_status');
  const [selectedModel, setSelectedModel] = useState('john-diagnostics-v1');
  const [modes, setModes] = useState<AIModeSpec[]>([]);
  const [selectedMode, setSelectedMode] = useState<AIModeId>('auto');
  const [selectedLanguage, setSelectedLanguage] = useState<LanguagePref>('auto');

  const [activeTab, setActiveTab] = useState<ActiveTab>('hud');
  const [assistantState, setAssistantState] = useState<AssistantState>('idle');
  const [conversations, setConversations] = useState<ConversationSummary[]>([]);
  const [activeConvId, setActiveConvId] = useState<number | null>(null);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [input, setInput] = useState('');
  const [chatError, setChatError] = useState<string | null>(null);
  const [systemStatus, setSystemStatus] = useState<SystemStatus | null>(null);

  const [autoSpeak, setAutoSpeak] = useState(false);
  const [voiceURI, setVoiceURI] = useState('');
  const [micId, setMicId] = useState('');
  const stopRecRef = useRef<(() => void) | null>(null);
  const abortChatRef = useRef<AbortController | null>(null);
  const messagesEndRef = useRef<HTMLDivElement | null>(null);
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const [attachedFile, setAttachedFile] = useState<File | null>(null);

  const bootstrap = useCallback(async () => {
    try {
      const h = await api.health();
      setHealth(h);
      const provs = await api.providers();
      setProviders(provs);
      api
        .modes()
        .then((res) => setModes(res.modes))
        .catch(() => {});

      const preferred =
        provs.find((p) => p.id === h.default_provider && p.configured) ||
        provs.find((p) => p.id !== 'local_status' && p.configured) ||
        provs.find((p) => p.id === 'local_status');
      if (preferred) {
        setSelectedProvider(preferred.id);
        setSelectedModel(preferred.default_model);
      }
    } catch {
      setHealth(null);
    }

    if (getStoredTokens()) {
      try {
        const me = await api.me();
        setUser(me);
      } catch {
        setUser(null);
      }
    }
    setBooting(false);
  }, []);

  useEffect(() => {
    bootstrap();
  }, [bootstrap]);

  const loadConversations = useCallback(async () => {
    if (!user) return;
    try {
      const list = await api.listConversations();
      setConversations(list);
    } catch {
      // handled in UI status
    }
  }, [user]);

  useEffect(() => {
    if (!user) return;
    loadConversations();
    api.systemStatus().then(setSystemStatus).catch(() => {});
    api
      .languageSettings()
      .then((ls) => {
        setSelectedLanguage(ls.preferred_language);
        setSelectedMode(ls.default_mode);
      })
      .catch(() => {});
  }, [user, loadConversations]);

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages]);

  const openConversation = async (id: number) => {
    setChatError(null);
    setActiveConvId(id);
    setActiveTab('hud');
    try {
      const detail = await api.getConversation(id);
      setMessages(detail.messages);
    } catch (err) {
      setChatError(err instanceof Error ? err.message : 'Failed to load conversation.');
    }
  };

  const handleNewSession = () => {
    stopSpeaking();
    setActiveConvId(null);
    setMessages([]);
    setChatError(null);
    setActiveTab('hud');
  };

  const handleDeleteConversation = async (id: number) => {
    try {
      await api.deleteConversation(id);
      setConversations((prev) => prev.filter((c) => c.id !== id));
      if (activeConvId === id) {
        setActiveConvId(null);
        setMessages([]);
      }
    } catch (err) {
      setChatError(err instanceof Error ? err.message : 'Could not delete conversation.');
    }
  };

  const sendMessage = async (textOverride?: string) => {
    const rawContent = (textOverride ?? input).trim();
    if ((!rawContent && !attachedFile) || assistantState === 'thinking') return;

    const currentFile = textOverride ? null : attachedFile;
    const content = rawContent || `Analyze attached file: ${currentFile?.name ?? ''}`;

    setChatError(null);
    setInput('');
    if (currentFile) {
      setAttachedFile(null);
      if (fileInputRef.current) fileInputRef.current.value = '';
    }
    stopSpeaking();

    const tempUserId = Date.now();
    const tempAssistantId = tempUserId + 1;
    const nowIso = new Date().toISOString();

    if (currentFile) {
      setMessages((prev) => [
        ...prev,
        {
          id: tempUserId,
          conversation_id: activeConvId ?? 0,
          role: 'user',
          content: `[Attached: ${currentFile.name}] ${rawContent || 'Analyze this file.'}`,
          created_at: nowIso,
        },
        {
          id: tempAssistantId,
          conversation_id: activeConvId ?? 0,
          role: 'assistant',
          content: '',
          provider: 'vision',
          mode: 'vision',
          created_at: nowIso,
        },
      ]);
      setAssistantState('thinking');
      try {
        const useCloud = selectedMode !== 'offline';
        const res = await api.analyzeVision(
          currentFile,
          rawContent || 'Describe and summarize this upload accurately.',
          selectedLanguage,
          useCloud
        );
        setMessages((prev) =>
          prev.map((m) =>
            m.id === tempAssistantId
              ? {
                  ...m,
                  content: res.analysis,
                  provider: res.engine,
                  mode: 'vision',
                  detected_language: res.detected_language,
                }
              : m
          )
        );
        setAssistantState('idle');
      } catch (err) {
        setChatError(err instanceof Error ? err.message : 'Vision analysis failed.');
        setAssistantState('error');
        setMessages((prev) => prev.filter((m) => m.id !== tempAssistantId));
        setTimeout(() => setAssistantState('idle'), 2500);
      }
      return;
    }

    setMessages((prev) => [
      ...prev,
      {
        id: tempUserId,
        conversation_id: activeConvId ?? 0,
        role: 'user',
        content,
        created_at: nowIso,
      },
      {
        id: tempAssistantId,
        conversation_id: activeConvId ?? 0,
        role: 'assistant',
        content: '',
        provider: selectedProvider,
        model: selectedModel,
        created_at: nowIso,
      },
    ]);

    setAssistantState('thinking');
    const controller = new AbortController();
    abortChatRef.current = controller;

    let accumulated = '';
    try {
      await api.streamChat(
        {
          conversation_id: activeConvId,
          message: content,
          provider: selectedProvider,
          model: selectedModel,
          mode: selectedMode,
          language: selectedLanguage,
        },
        {
          onMeta: (meta) => {
            if (!activeConvId) setActiveConvId(meta.conversation_id);
            setMessages((prev) =>
              prev.map((m) =>
                m.id === tempAssistantId
                  ? {
                      ...m,
                      provider: meta.provider,
                      model: meta.model,
                      mode: meta.mode,
                      detected_language: meta.detected_language,
                    }
                  : m
              )
            );
          },
          onDelta: (chunk) => {
            accumulated += chunk;
            setMessages((prev) =>
              prev.map((m) =>
                m.id === tempAssistantId ? { ...m, content: accumulated } : m
              )
            );
          },
          onDone: () => {
            loadConversations();
          },
        },
        controller.signal
      );

      if (autoSpeak && accumulated) {
        setAssistantState('speaking');
        speakText(accumulated, {
          voiceURI,
          onEnd: () => setAssistantState('idle'),
        });
      } else {
        setAssistantState('idle');
      }
    } catch (err) {
      if ((err as Error).name === 'AbortError') {
        setAssistantState('idle');
        return;
      }
      const msg = err instanceof Error ? err.message : 'Unable to reach AI provider.';
      setChatError(msg);
      setAssistantState('error');
      setMessages((prev) => prev.filter((m) => m.id !== tempAssistantId));
      setTimeout(() => setAssistantState('idle'), 2500);
    } finally {
      abortChatRef.current = null;
    }
  };

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    sendMessage();
  };

  const toggleVoiceInput = () => {
    if (assistantState === 'listening') {
      stopRecRef.current?.();
      stopRecRef.current = null;
      setAssistantState('idle');
      return;
    }

    stopSpeaking();
    setChatError(null);
    setAssistantState('listening');

    const stop = startRecognition({
      onTranscript: (transcript, isFinal) => {
        setInput(transcript);
        if (isFinal) {
          stopRecRef.current = null;
          setAssistantState('idle');
          sendMessage(transcript);
        }
      },
      onError: (err) => {
        setChatError(`Voice input error: ${err}`);
        setAssistantState('error');
        setTimeout(() => setAssistantState('idle'), 2000);
      },
      onEnd: () => {
        stopRecRef.current = null;
        setAssistantState((prev) => (prev === 'listening' ? 'idle' : prev));
      },
    });
    stopRecRef.current = stop;
  };

  const handleStopAll = () => {
    abortChatRef.current?.abort();
    stopRecRef.current?.();
    stopSpeaking();
    setAssistantState('idle');
  };

  const handleLogout = async () => {
    handleStopAll();
    await api.logout();
    setUser(null);
    setConversations([]);
    setMessages([]);
    setActiveConvId(null);
  };

  if (booting) {
    return (
      <div className="hud-grid flex h-screen items-center justify-center">
        <JohnCore state="thinking" size={180} />
      </div>
    );
  }

  if (!user) {
    return (
      <AuthGate
        backendOnline={health?.status === 'online'}
        googleClientId={health?.google_client_id}
        onRetryConnection={bootstrap}
        onAuthenticated={(u) => setUser(u)}
      />
    );
  }

  const navItems: { id: ActiveTab; label: string; icon: typeof Cpu }[] = [
    { id: 'hud', label: 'Command', icon: Cpu },
    { id: 'voice', label: 'Voice Live', icon: Mic },
    { id: 'agent-chat', label: 'Agent Chat', icon: MessagesSquare },
    { id: 'intelligence', label: 'Intelligence', icon: Network },
    { id: 'pc', label: 'PC Agent', icon: Monitor },
    { id: 'agents', label: 'Agents', icon: Bot },
    { id: 'tasks', label: 'Tasks', icon: CheckSquare },
    { id: 'memory', label: 'Memory', icon: Brain },
    { id: 'security', label: 'Security', icon: Shield },
    { id: 'settings', label: 'Settings', icon: Settings },
  ];

  return (
    <div className="hud-grid flex h-screen w-screen overflow-hidden text-slate-100">
      {/* Left Sidebar */}
      <aside className="flex w-60 shrink-0 flex-col border-r border-slate-800/80 bg-[#0c111b] px-3 py-4">
        <div className="flex items-center justify-between px-2">
          <div className="flex items-center gap-2.5">
            <div className="flex h-7 w-7 items-center justify-center rounded-lg bg-sky-500/15 text-xs font-bold text-sky-300 ring-1 ring-sky-400/25">
              J
            </div>
            <div>
              <div className="text-sm font-semibold tracking-tight text-white">JOHN AI</div>
              <div className="text-[10px] text-slate-500">
                v0.1.0 · {health ? 'Online' : 'Offline'}
              </div>
            </div>
          </div>
          <span
            className={`h-2 w-2 rounded-full ${
              health ? 'bg-emerald-400' : 'bg-rose-400'
            }`}
            title={health ? 'Backend online' : 'Backend offline'}
          />
        </div>

        <nav className="mt-5 space-y-0.5">
          {navItems.map(({ id, label, icon: Icon }) => (
            <button
              key={id}
              type="button"
              onClick={() => setActiveTab(id)}
              className={`flex w-full items-center gap-2.5 rounded-lg px-2.5 py-2 text-[13px] font-medium transition ${
                activeTab === id
                  ? 'bg-slate-800/90 text-white shadow-sm ring-1 ring-slate-700/80'
                  : 'text-slate-400 hover:bg-slate-800/45 hover:text-slate-200'
              }`}
            >
              <Icon className={`h-4 w-4 ${activeTab === id ? 'text-sky-400' : 'text-slate-500'}`} />
              {label}
            </button>
          ))}
        </nav>

        <div className="mt-6 flex items-center justify-between px-2">
          <span className="text-[11px] font-medium text-slate-500">Recent Chats</span>
          <button
            type="button"
            onClick={handleNewSession}
            className="inline-flex items-center gap-1 rounded-md px-1.5 py-1 text-[11px] font-medium text-sky-300 transition hover:bg-slate-800/70"
          >
            <MessageSquarePlus className="h-3.5 w-3.5" /> New
          </button>
        </div>

        <div className="mt-1.5 flex-1 space-y-0.5 overflow-y-auto px-0.5">
          {conversations.length === 0 && (
            <p className="px-2 py-3 text-xs text-slate-600">No saved conversations yet.</p>
          )}
          {conversations.map((conv) => (
            <div
              key={conv.id}
              className={`group flex items-center justify-between rounded-lg px-2.5 py-1.5 text-xs transition ${
                activeConvId === conv.id && activeTab === 'hud'
                  ? 'bg-slate-800/80 text-white'
                  : 'text-slate-400 hover:bg-slate-800/40 hover:text-slate-200'
              }`}
            >
              <button
                type="button"
                onClick={() => openConversation(conv.id)}
                className="flex-1 truncate text-left"
              >
                {conv.title}
              </button>
              <button
                type="button"
                onClick={() => handleDeleteConversation(conv.id)}
                className="ml-1 hidden rounded p-0.5 text-slate-500 hover:text-rose-300 group-hover:block"
                title="Delete session"
              >
                <Trash2 className="h-3.5 w-3.5" />
              </button>
            </div>
          ))}
        </div>

        <div className="mt-3 rounded-xl border border-slate-800/90 bg-slate-900/60 px-3 py-2.5 text-[11px]">
          <div className="flex items-center justify-between">
            <span className="font-medium text-slate-300 truncate">{user.full_name}</span>
            <span className="rounded bg-slate-800 px-1.5 py-0.5 font-mono text-[9px] text-sky-300">
              {selectedProvider}
            </span>
          </div>
          <div className="mt-0.5 truncate font-mono text-[10px] text-slate-500">{selectedModel}</div>
        </div>
      </aside>

      {/* Main Content */}
      <main className="flex flex-1 flex-col overflow-hidden">
        <header className="flex h-14 shrink-0 items-center justify-between border-b border-slate-800/80 bg-[#0c111b]/70 px-6 backdrop-blur-sm">
          <div>
            <h1 className="text-sm font-semibold tracking-tight text-white">
              {activeTab === 'hud'
                ? 'Command'
                : activeTab === 'voice'
                ? 'Live Voice — Telugu & English'
                : activeTab === 'agent-chat'
                ? 'Agent Chat'
                : activeTab === 'intelligence'
                ? 'Intelligence — Task Loop, Knowledge Graph & Routines'
                : activeTab === 'pc'
                ? 'PC Agent'
                : activeTab === 'agents'
                ? '12-Agent Coordinator'
                : activeTab === 'tasks'
                ? 'Tasks & Notes'
                : activeTab === 'memory'
                ? 'Memory'
                : activeTab === 'security'
                ? 'Security & Permissions'
                : 'Settings'}
            </h1>
            <p className="text-[11px] text-slate-500">
              {systemStatus
                ? `${systemStatus.platform} · ${systemStatus.cpu_count} cores`
                : 'Personal AI Assistant'}
            </p>
          </div>

          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => {
                if (autoSpeak) stopSpeaking();
                setAutoSpeak((v) => !v);
              }}
              className={`flex items-center gap-1.5 rounded-lg border px-2.5 py-1.5 text-xs font-medium transition ${
                autoSpeak
                  ? 'border-sky-500/40 bg-sky-500/15 text-sky-200'
                  : 'border-slate-800 bg-slate-900/70 text-slate-400 hover:text-slate-200'
              }`}
              title="Toggle automatic voice output"
            >
              {autoSpeak ? <Volume2 className="h-3.5 w-3.5" /> : <VolumeX className="h-3.5 w-3.5" />}
              Voice {autoSpeak ? 'On' : 'Off'}
            </button>
            {(assistantState === 'speaking' ||
              assistantState === 'listening' ||
              assistantState === 'thinking') && (
              <button
                type="button"
                onClick={handleStopAll}
                className="flex items-center gap-1 rounded-lg border border-rose-500/35 bg-rose-950/40 px-2.5 py-1.5 text-xs font-medium text-rose-200 hover:bg-rose-500/20"
              >
                <Square className="h-3 w-3" /> Stop
              </button>
            )}
          </div>
        </header>

        <div className="min-h-0 flex-1 p-5">
          <AnimatePresence mode="wait">
            {activeTab === 'hud' && (
              <motion.div
                key="hud"
                initial={{ opacity: 0, y: 6 }}
                animate={{ opacity: 1, y: 0 }}
                exit={{ opacity: 0, y: -4 }}
                transition={{ duration: 0.16 }}
                className="grid h-full grid-cols-1 gap-5 xl:grid-cols-12"
              >
                {/* Core Visualization Column */}
                <section className="glass-panel flex flex-col items-center justify-between rounded-2xl p-5 xl:col-span-3">
                  <div className="w-full text-center">
                    <div className="text-xs font-medium text-slate-400">Assistant Status</div>
                  </div>

                  <div className="flex flex-col items-center gap-3">
                    <JohnCore state={assistantState} size={172} />
                    <Waveform state={assistantState} />
                  </div>

                  <div className="w-full space-y-2.5">
                    <div className="grid grid-cols-2 gap-2 text-xs">
                      <div className="rounded-xl border border-slate-800/80 bg-slate-900/60 p-2.5">
                        <div className="text-[10px] text-slate-500">Auth</div>
                        <div className="mt-0.5 font-mono text-[11px] font-medium text-emerald-300">
                          {health?.password_hash_backend || 'secure'}
                        </div>
                      </div>
                      <div className="rounded-xl border border-slate-800/80 bg-slate-900/60 p-2.5">
                        <div className="text-[10px] text-slate-500">Tools</div>
                        <div className="mt-0.5 text-[11px] font-medium text-slate-200">
                          Policy-gated
                        </div>
                      </div>
                    </div>

                    <div className="space-y-1.5 pt-1">
                      <div className="text-[10px] font-medium text-slate-500">Quick prompts</div>
                      <div className="flex flex-wrap gap-1.5">
                        {['What is my CPU usage?', 'Check my battery level', 'What can you do?'].map(
                          (prompt) => (
                            <button
                              key={prompt}
                              type="button"
                              onClick={() => sendMessage(prompt)}
                              className="rounded-lg border border-slate-800 bg-slate-900/70 px-2.5 py-1 text-[11px] text-slate-300 transition hover:border-slate-600 hover:bg-slate-800 hover:text-white"
                            >
                              {prompt}
                            </button>
                          )
                        )}
                      </div>
                    </div>
                  </div>
                </section>

                {/* Chat Panel */}
                <section className="glass-panel flex min-h-0 flex-col rounded-2xl xl:col-span-9">
                  <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-800/80 px-4 py-2.5">
                    <div className="flex flex-wrap items-center gap-1">
                      {(modes.length > 0
                        ? modes.map((m) => m.id)
                        : ([
                            'auto',
                            'fast',
                            'thinking',
                            'research',
                            'coding',
                            'voice',
                            'vision',
                            'learning',
                            'agent',
                            'offline',
                          ] as AIModeId[])
                      ).map((mId) => (
                        <button
                          key={mId}
                          type="button"
                          onClick={() => {
                            setSelectedMode(mId);
                            api.setModePreference(mId).catch(() => {});
                          }}
                          className={`rounded-md px-2.5 py-1 text-[11px] font-medium capitalize transition ${
                            selectedMode === mId
                              ? 'bg-sky-500/15 text-sky-200 ring-1 ring-sky-500/35'
                              : 'text-slate-400 hover:bg-slate-800/60 hover:text-slate-200'
                          }`}
                          title={modes.find((m) => m.id === mId)?.description || mId}
                        >
                          {mId}
                        </button>
                      ))}
                    </div>

                    <select
                      aria-label="Language"
                      value={selectedLanguage}
                      onChange={(e) => {
                        const lang = e.target.value as LanguagePref;
                        setSelectedLanguage(lang);
                        api.setLanguagePreference(lang).catch(() => {});
                      }}
                      className="rounded-lg border border-slate-700/80 bg-slate-900 px-2.5 py-1 text-xs text-slate-200 outline-none focus:border-sky-500"
                    >
                      <option value="auto">Auto language</option>
                      <option value="en">English</option>
                      <option value="te">తెలుగు (Telugu)</option>
                      <option value="te-en">Telugu + English</option>
                      <option value="te-roman">Roman Telugu</option>
                    </select>
                  </div>

                  <div className="min-h-0 flex-1 space-y-4 overflow-y-auto px-5 py-4">
                    {messages.length === 0 && (
                      <div className="flex h-full flex-col items-center justify-center text-center">
                        <div className="text-base font-semibold tracking-tight text-white">
                          How can I help today?
                        </div>
                        <p className="mt-1.5 max-w-md text-xs leading-relaxed text-slate-400">
                          Ask anything in English or Telugu, attach an image or document, or check
                          live Dell G15 hardware status directly from chat.
                        </p>
                      </div>
                    )}

                    {messages.map((msg) => (
                      <div
                        key={msg.id}
                        className={`flex ${msg.role === 'user' ? 'justify-end' : 'justify-start'}`}
                      >
                        <div
                          className={`max-w-[82%] rounded-2xl px-4 py-3 text-[13px] leading-relaxed ${
                            msg.role === 'user'
                              ? 'bg-sky-500/15 text-slate-100 ring-1 ring-sky-500/25'
                              : 'border border-slate-800/90 bg-slate-900/75 text-slate-200'
                          }`}
                        >
                          <div className="mb-1.5 flex items-center justify-between gap-4 text-[10px] text-slate-500">
                            <span className="font-medium text-slate-300">
                              {msg.role === 'user' ? user.full_name : 'JOHN'}
                            </span>
                            <span className="flex items-center gap-1.5 font-mono">
                              {msg.mode && <span className="text-sky-400">{msg.mode}</span>}
                              {msg.detected_language && <span>{msg.detected_language}</span>}
                              {msg.provider && <span>{msg.provider}</span>}
                            </span>
                          </div>
                          {msg.content ? (
                            msg.role === 'assistant' ? (
                              <MessageBody content={msg.content} />
                            ) : (
                              <div className="whitespace-pre-wrap">{msg.content}</div>
                            )
                          ) : (
                            <span className="inline-flex items-center gap-1 text-xs text-sky-300">
                              Thinking…
                            </span>
                          )}
                          {msg.role === 'assistant' && msg.content && (
                            <div className="mt-2 flex justify-end">
                              <button
                                type="button"
                                onClick={() => {
                                  setAssistantState('speaking');
                                  speakText(msg.content, {
                                    voiceURI,
                                    onEnd: () => setAssistantState('idle'),
                                  });
                                }}
                                className="inline-flex items-center gap-1 rounded px-1.5 py-0.5 text-[11px] text-slate-400 transition hover:bg-slate-800 hover:text-slate-200"
                              >
                                <Volume2 className="h-3 w-3" /> Read aloud
                              </button>
                            </div>
                          )}
                        </div>
                      </div>
                    ))}
                    <div ref={messagesEndRef} />
                  </div>

                  {chatError && (
                    <div className="mx-4 mb-2 rounded-lg border border-rose-500/35 bg-rose-950/35 px-3 py-2 text-xs text-rose-200">
                      {chatError}
                    </div>
                  )}

                  {attachedFile && (
                    <div className="mx-4 mb-2 flex items-center justify-between rounded-lg border border-slate-700 bg-slate-900 px-3 py-1.5 font-mono text-[11px] text-slate-200">
                      <span className="truncate">
                        Attached: {attachedFile.name} ({Math.max(1, Math.round(attachedFile.size / 1024))} KB)
                      </span>
                      <button
                        type="button"
                        onClick={() => {
                          setAttachedFile(null);
                          if (fileInputRef.current) fileInputRef.current.value = '';
                        }}
                        className="ml-2 text-slate-400 hover:text-rose-300"
                        title="Remove attachment"
                      >
                        <X className="h-3.5 w-3.5" />
                      </button>
                    </div>
                  )}

                  <form
                    onSubmit={handleSubmit}
                    className="flex items-center gap-2 border-t border-slate-800/80 p-3"
                  >
                    <input
                      ref={fileInputRef}
                      type="file"
                      accept="image/png,image/jpeg,image/webp,.txt,.md,.csv,.json"
                      className="hidden"
                      onChange={(e) => {
                        const file = e.target.files?.[0] ?? null;
                        setAttachedFile(file);
                      }}
                    />
                    <button
                      type="button"
                      onClick={() => fileInputRef.current?.click()}
                      className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl border border-slate-700/80 bg-slate-900 text-slate-300 transition hover:border-slate-500 hover:text-white"
                      title="Attach image or text document (PNG/JPG/WEBP/TXT/MD/CSV/JSON)"
                    >
                      <Paperclip className="h-4 w-4" />
                    </button>
                    <button
                      type="button"
                      onClick={toggleVoiceInput}
                      className={`flex h-10 w-10 shrink-0 items-center justify-center rounded-xl border transition ${
                        assistantState === 'listening'
                          ? 'border-sky-400 bg-sky-500/20 text-sky-200'
                          : 'border-slate-700/80 bg-slate-900 text-slate-300 hover:border-slate-500 hover:text-white'
                      }`}
                      title="Push to talk"
                    >
                      {assistantState === 'listening' ? (
                        <MicOff className="h-4 w-4" />
                      ) : (
                        <Mic className="h-4 w-4" />
                      )}
                    </button>

                    <input
                      value={input}
                      onChange={(e) => setInput(e.target.value)}
                      placeholder="Message JOHN…"
                      className="h-10 flex-1 rounded-xl border border-slate-700/80 bg-slate-900/90 px-4 text-[13px] text-slate-100 placeholder-slate-500 outline-none transition focus:border-sky-500"
                    />

                    <button
                      type="submit"
                      disabled={(!input.trim() && !attachedFile) || assistantState === 'thinking'}
                      className="flex h-10 items-center gap-1.5 rounded-xl bg-sky-500 px-4 text-xs font-semibold text-slate-950 transition hover:bg-sky-400 disabled:cursor-not-allowed disabled:opacity-40"
                    >
                      <Send className="h-3.5 w-3.5" /> Send
                    </button>
                  </form>
                </section>
              </motion.div>
            )}

            {activeTab === 'voice' && (
              <motion.div
                key="voice"
                initial={{ opacity: 0, y: 8 }}
                animate={{ opacity: 1, y: 0 }}
                exit={{ opacity: 0 }}
                className="h-full"
              >
                <VoiceView
                  selectedProvider={selectedProvider}
                  selectedModel={selectedModel}
                  selectedMode={selectedMode}
                  selectedLanguage={selectedLanguage}
                  voiceURI={voiceURI}
                  ownerName={user.full_name || 'Roopeswara'}
                />
              </motion.div>
            )}

            {activeTab === 'agent-chat' && (
              <motion.div
                key="agent-chat"
                initial={{ opacity: 0, y: 8 }}
                animate={{ opacity: 1, y: 0 }}
                exit={{ opacity: 0 }}
                className="h-full"
              >
                <AgentChatView />
              </motion.div>
            )}

            {activeTab === 'intelligence' && (
              <motion.div
                key="intelligence"
                initial={{ opacity: 0, y: 6 }}
                animate={{ opacity: 1, y: 0 }}
                exit={{ opacity: 0 }}
                className="h-full"
              >
                <IntelligenceView />
              </motion.div>
            )}

            {activeTab === 'pc' && (
              <motion.div
                key="pc"
                initial={{ opacity: 0, y: 8 }}
                animate={{ opacity: 1, y: 0 }}
                exit={{ opacity: 0 }}
                className="h-full"
              >
                <PcAgentView />
              </motion.div>
            )}

            {activeTab === 'agents' && (
              <motion.div
                key="agents"
                initial={{ opacity: 0, y: 8 }}
                animate={{ opacity: 1, y: 0 }}
                exit={{ opacity: 0 }}
                className="h-full"
              >
                <AgentsView />
              </motion.div>
            )}

            {activeTab === 'tasks' && (
              <motion.div
                key="tasks"
                initial={{ opacity: 0, y: 8 }}
                animate={{ opacity: 1, y: 0 }}
                exit={{ opacity: 0 }}
                className="h-full"
              >
                <TasksView />
              </motion.div>
            )}

            {activeTab === 'memory' && (
              <motion.div
                key="memory"
                initial={{ opacity: 0, y: 8 }}
                animate={{ opacity: 1, y: 0 }}
                exit={{ opacity: 0 }}
                className="h-full"
              >
                <MemoryView />
              </motion.div>
            )}

            {activeTab === 'security' && (
              <motion.div
                key="security"
                initial={{ opacity: 0, y: 8 }}
                animate={{ opacity: 1, y: 0 }}
                exit={{ opacity: 0 }}
                className="h-full"
              >
                <SecurityView />
              </motion.div>
            )}

            {activeTab === 'settings' && (
              <motion.div
                key="settings"
                initial={{ opacity: 0, y: 8 }}
                animate={{ opacity: 1, y: 0 }}
                exit={{ opacity: 0 }}
                className="h-full"
              >
                <SettingsView
                  user={user}
                  providers={providers}
                  selectedProvider={selectedProvider}
                  selectedModel={selectedModel}
                  autoSpeak={autoSpeak}
                  voiceURI={voiceURI}
                  micId={micId}
                  onChangeProvider={(id, model) => {
                    setSelectedProvider(id);
                    setSelectedModel(model);
                  }}
                  onChangeAutoSpeak={setAutoSpeak}
                  onChangeVoiceURI={setVoiceURI}
                  onChangeMicId={setMicId}
                  onLogout={handleLogout}
                  onReconnect={bootstrap}
                />
              </motion.div>
            )}
          </AnimatePresence>
        </div>
      </main>
    </div>
  );
}

export default App;
