import { FormEvent, useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  CheckCircle2,
  Hash,
  Inbox,
  MessageSquareText,
  Plus,
  Send,
  Settings2,
  ShieldAlert,
  Sparkles,
  Trash2,
  X,
  XCircle,
} from 'lucide-react';
import { api } from '../lib/api';
import { MessageBody } from './MessageBody';
import type {
  AgentChatApproval,
  AgentChatChannel,
  AgentChatInbox,
  AgentChatMessage,
  AgentChatProfile,
} from '../types';

const AGENT_COLORS: Record<string, string> = {
  master: 'bg-cyan-500/25 text-cyan-200 ring-cyan-400/40',
  coding: 'bg-emerald-500/25 text-emerald-200 ring-emerald-400/40',
  data_analysis: 'bg-violet-500/25 text-violet-200 ring-violet-400/40',
  research: 'bg-sky-500/25 text-sky-200 ring-sky-400/40',
  language: 'bg-amber-500/25 text-amber-200 ring-amber-400/40',
  memory: 'bg-indigo-500/25 text-indigo-200 ring-indigo-400/40',
  planning: 'bg-teal-500/25 text-teal-200 ring-teal-400/40',
  verification: 'bg-lime-500/25 text-lime-200 ring-lime-400/40',
  security: 'bg-rose-500/25 text-rose-200 ring-rose-400/40',
  automation: 'bg-orange-500/25 text-orange-200 ring-orange-400/40',
  voice: 'bg-fuchsia-500/25 text-fuchsia-200 ring-fuchsia-400/40',
  vision: 'bg-blue-500/25 text-blue-200 ring-blue-400/40',
};

function agentInitials(name: string): string {
  const parts = name.split('_');
  if (parts.length >= 2) return (parts[0][0] + parts[1][0]).toUpperCase();
  return name.slice(0, 2).toUpperCase();
}

function formatTime(iso: string): string {
  try {
    return new Date(iso).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
  } catch {
    return '';
  }
}

type DrawerMode = 'none' | 'thread' | 'agent-settings' | 'inbox' | 'new-channel';

export function AgentChatView() {
  const [channels, setChannels] = useState<AgentChatChannel[]>([]);
  const [dms, setDms] = useState<AgentChatChannel[]>([]);
  const [agents, setAgents] = useState<AgentChatProfile[]>([]);
  const [pendingCount, setPendingCount] = useState(0);

  const [activeChannelId, setActiveChannelId] = useState<number | null>(null);
  const [activeChannel, setActiveChannel] = useState<AgentChatChannel | null>(null);
  const [messages, setMessages] = useState<AgentChatMessage[]>([]);
  const [lastRouterNote, setLastRouterNote] = useState<string | null>(null);

  const [composer, setComposer] = useState('');
  const [useLlm, setUseLlm] = useState(true);
  const [sending, setSending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [expandedTraceIds, setExpandedTraceIds] = useState<Record<number, boolean>>({});

  const [drawer, setDrawer] = useState<DrawerMode>('none');
  const [threadParent, setThreadParent] = useState<AgentChatMessage | null>(null);
  const [threadReplies, setThreadReplies] = useState<AgentChatMessage[]>([]);
  const [threadInput, setThreadInput] = useState('');

  const [editingAgent, setEditingAgent] = useState<AgentChatProfile | null>(null);
  const [savingProfile, setSavingProfile] = useState(false);
  const [inbox, setInbox] = useState<AgentChatInbox | null>(null);

  const [newChName, setNewChName] = useState('');
  const [newChDesc, setNewChDesc] = useState('');
  const [newChMembers, setNewChMembers] = useState<string[]>(['master', 'planning', 'security']);

  const endRef = useRef<HTMLDivElement | null>(null);

  const loadBootstrap = useCallback(async (selectFirst = false) => {
    try {
      const data = await api.agentChatBootstrap();
      setChannels(data.channels);
      setDms(data.dms);
      setAgents(data.agents);
      setPendingCount(data.pending_approvals_count);
      if (selectFirst && data.channels.length > 0) {
        setActiveChannelId((prev) => prev ?? data.channels[0].id);
      }
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to load Agent Chat workspace.');
    }
  }, []);

  const loadMessages = useCallback(async (channelId: number) => {
    try {
      const data = await api.agentChatMessages(channelId);
      setActiveChannel(data.channel);
      setMessages(data.messages);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load messages.');
    }
  }, []);

  useEffect(() => {
    loadBootstrap(true);
  }, [loadBootstrap]);

  useEffect(() => {
    if (activeChannelId !== null) {
      loadMessages(activeChannelId);
    }
  }, [activeChannelId, loadMessages]);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages.length]);

  const agentMap = useMemo(
    () => Object.fromEntries(agents.map((a) => [a.agent_name, a])),
    [agents]
  );

  // Live @mention autocomplete when composer ends with "@token"
  const mentionSuggestions = useMemo(() => {
    const match = composer.match(/(?:^|\s)@([a-z0-9_]*)$/i);
    if (!match) return [];
    const q = match[1].toLowerCase();
    return agents
      .filter((a) => a.agent_name.includes(q) || a.role_title.toLowerCase().includes(q))
      .slice(0, 6);
  }, [composer, agents]);

  const insertMention = (agentName: string) => {
    setComposer((prev) => prev.replace(/(^|\s)@[a-z0-9_]*$/i, `$1@${agentName} `));
  };

  const handleSend = async (e: FormEvent) => {
    e.preventDefault();
    const text = composer.trim();
    if (!text || !activeChannelId || sending) return;
    setSending(true);
    setComposer('');
    setError(null);
    try {
      const res = await api.agentChatSendMessage(activeChannelId, text, null, useLlm);
      setMessages((prev) => [...prev, res.user_message, ...res.agent_messages]);
      setLastRouterNote(res.router.rationale);
      if (res.approvals_created.length > 0) {
        setPendingCount((c) => c + res.approvals_created.length);
      }
      loadBootstrap(false);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to send message.');
      setComposer(text);
    } finally {
      setSending(false);
    }
  };

  const openThread = async (msg: AgentChatMessage) => {
    setDrawer('thread');
    setThreadParent(msg);
    setThreadReplies([]);
    try {
      const data = await api.agentChatThread(msg.id);
      setThreadParent(data.parent);
      setThreadReplies(data.replies);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load thread.');
    }
  };

  const handleSendThread = async (e: FormEvent) => {
    e.preventDefault();
    const text = threadInput.trim();
    if (!text || !activeChannelId || !threadParent || sending) return;
    setSending(true);
    setThreadInput('');
    try {
      const res = await api.agentChatSendMessage(activeChannelId, text, threadParent.id, useLlm);
      setThreadReplies((prev) => [...prev, res.user_message, ...res.agent_messages]);
      setMessages((prev) =>
        prev.map((m) =>
          m.id === threadParent.id
            ? {
                ...m,
                thread_reply_count:
                  m.thread_reply_count + 1 + res.agent_messages.length,
              }
            : m
        )
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Thread reply failed.');
    } finally {
      setSending(false);
    }
  };

  const handleOpenDm = async (agentName: string) => {
    try {
      const dm = await api.agentChatOpenDm(agentName);
      setActiveChannelId(dm.id);
      setDrawer('none');
      loadBootstrap(false);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not open DM.');
    }
  };

  const handleCreateChannel = async (e: FormEvent) => {
    e.preventDefault();
    if (!newChName.trim()) return;
    try {
      const ch = await api.agentChatCreateChannel({
        name: newChName.trim(),
        description: newChDesc.trim(),
        members: newChMembers,
      });
      setNewChName('');
      setNewChDesc('');
      setDrawer('none');
      await loadBootstrap(false);
      setActiveChannelId(ch.id);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not create channel.');
    }
  };

  const handleDeleteChannel = async (channelId: number) => {
    try {
      await api.agentChatDeleteChannel(channelId);
      const next = channels.find((c) => c.id !== channelId);
      setActiveChannelId(next ? next.id : null);
      loadBootstrap(false);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not delete channel.');
    }
  };

  const handleDecideApproval = async (approval: AgentChatApproval, approved: boolean) => {
    try {
      const updated = await api.agentChatDecideApproval(approval.id, approved);
      setMessages((prev) =>
        prev.map((m) => (m.approval?.id === updated.id ? { ...m, approval: updated } : m))
      );
      if (activeChannelId) loadMessages(activeChannelId);
      if (drawer === 'inbox') {
        const ib = await api.agentChatInbox();
        setInbox(ib);
      }
      loadBootstrap(false);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Approval decision failed.');
    }
  };

  const openInbox = async () => {
    setDrawer('inbox');
    try {
      const data = await api.agentChatInbox();
      setInbox(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load inbox.');
    }
  };

  const openAgentSettings = (agent: AgentChatProfile) => {
    setEditingAgent({ ...agent });
    setDrawer('agent-settings');
  };

  const saveAgentSettings = async () => {
    if (!editingAgent) return;
    setSavingProfile(true);
    try {
      await api.agentChatUpdateProfile(editingAgent.agent_name, {
        role_title: editingAgent.role_title,
        instructions: editingAgent.instructions,
        preferred_provider: editingAgent.preferred_provider,
        preferred_model: editingAgent.preferred_model,
        monthly_budget_usd: editingAgent.monthly_budget_usd,
        enabled: editingAgent.enabled,
      });
      await loadBootstrap(false);
      setDrawer('none');
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not save agent profile.');
    } finally {
      setSavingProfile(false);
    }
  };

  const renderMessage = (m: AgentChatMessage, compact = false) => {
    const isUser = m.author_type === 'user';
    const isSys = m.author_type === 'system';
    const badgeClass =
      AGENT_COLORS[m.author_name] || 'bg-cyan-500/20 text-cyan-200 ring-cyan-400/35';
    const profile = agentMap[m.author_name];
    const traceOpen = !!expandedTraceIds[m.id];

    if (isSys) {
      return (
        <div
          key={m.id}
          className="rounded-lg border border-slate-700/60 bg-slate-900/60 px-3 py-2 text-[11px] text-slate-300"
        >
          <span className="font-mono text-[10px] uppercase text-cyan-300">
            [{m.routed_by || 'system'}]
          </span>{' '}
          {m.content}
        </div>
      );
    }

    return (
      <div
        key={m.id}
        className={`group flex gap-3 rounded-xl px-2.5 py-2 transition hover:bg-slate-900/45 ${
          isUser ? 'bg-cyan-950/15' : ''
        }`}
      >
        <div
          className={`flex h-8 w-8 shrink-0 items-center justify-center rounded-lg font-mono text-[11px] font-bold ring-1 ${
            isUser ? 'bg-slate-800 text-cyan-100 ring-cyan-400/30' : badgeClass
          }`}
          title={isUser ? m.author_name : profile?.role_title || m.author_name}
        >
          {isUser ? m.author_name.slice(0, 2).toUpperCase() : agentInitials(m.author_name)}
        </div>

        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-2">
            <span className="text-xs font-semibold text-slate-100">
              {isUser ? m.author_name : profile?.display_name || m.author_name}
            </span>
            {!isUser && (
              <span className="rounded bg-slate-800 px-1.5 py-0.5 font-mono text-[9px] uppercase text-cyan-300">
                @{m.author_name}
              </span>
            )}
            {m.routed_by && (
              <span className="rounded-full border border-slate-800/80 bg-cyan-950/40 px-2 py-0.5 font-mono text-[9px] text-cyan-300/90">
                {m.routed_by}
              </span>
            )}
            <span className="font-mono text-[10px] text-slate-500">{formatTime(m.created_at)}</span>
          </div>

          <div className="mt-1 text-[13px] leading-relaxed text-slate-200">
            {isUser ? (
              <div className="whitespace-pre-wrap">{m.content}</div>
            ) : (
              <MessageBody content={m.content} />
            )}
          </div>

          {m.approval && (
            <div className="mt-2.5 max-w-md rounded-xl border border-amber-400/45 bg-amber-950/25 p-3">
              <div className="flex items-center justify-between gap-2">
                <span className="flex items-center gap-1.5 font-mono text-[10px] font-semibold uppercase text-amber-300">
                  <ShieldAlert className="h-3.5 w-3.5" />
                  {m.approval.action_title}
                </span>
                <span
                  className={`rounded px-1.5 py-0.5 font-mono text-[9px] uppercase ${
                    m.approval.status === 'approved'
                      ? 'bg-emerald-500/20 text-emerald-300'
                      : m.approval.status === 'declined'
                      ? 'bg-rose-500/20 text-rose-300'
                      : 'bg-amber-500/20 text-amber-200'
                  }`}
                >
                  {m.approval.status}
                </span>
              </div>
              <p className="mt-1 text-[11px] text-slate-300">{m.approval.action_details}</p>
              {m.approval.execution_result && (
                <p className="mt-1.5 rounded bg-slate-900/85 px-2 py-1 font-mono text-[10px] text-slate-300">
                  {m.approval.execution_result}
                </p>
              )}
              {m.approval.status === 'pending' && (
                <div className="mt-2.5 flex gap-2">
                  <button
                    type="button"
                    onClick={() => handleDecideApproval(m.approval!, true)}
                    className="inline-flex items-center gap-1 rounded-lg bg-emerald-500/25 px-3 py-1 text-[11px] font-semibold text-emerald-200 ring-1 ring-emerald-400/45 hover:bg-emerald-500/35"
                  >
                    <CheckCircle2 className="h-3.5 w-3.5" /> Approve
                  </button>
                  <button
                    type="button"
                    onClick={() => handleDecideApproval(m.approval!, false)}
                    className="inline-flex items-center gap-1 rounded-lg bg-rose-500/20 px-3 py-1 text-[11px] font-semibold text-rose-200 ring-1 ring-rose-400/40 hover:bg-rose-500/30"
                  >
                    <XCircle className="h-3.5 w-3.5" /> Decline
                  </button>
                </div>
              )}
            </div>
          )}

          {!isUser && !compact && (
            <div className="mt-1.5 flex flex-wrap items-center gap-3 text-[10px] text-slate-400">
              <button
                type="button"
                onClick={() => openThread(m)}
                className="inline-flex items-center gap-1 hover:text-cyan-300"
              >
                <MessageSquareText className="h-3 w-3" />
                {m.thread_reply_count > 0 ? `${m.thread_reply_count} replies` : 'Reply in thread'}
              </button>
              <button
                type="button"
                onClick={() =>
                  setExpandedTraceIds((prev) => ({ ...prev, [m.id]: !prev[m.id] }))
                }
                className="font-mono hover:text-cyan-300"
              >
                {m.provider}
                {m.model ? `/${m.model}` : ''}
                {m.estimated_cost_usd > 0 ? ` • ~$${m.estimated_cost_usd.toFixed(5)}` : ''}
                {traceOpen ? ' ▲' : ' ▼'}
              </button>
            </div>
          )}

          {traceOpen && (
            <pre className="mt-1.5 max-h-28 overflow-auto rounded-lg border border-slate-800 bg-slate-950/85 p-2 font-mono text-[10px] text-slate-400">
              {JSON.stringify(m.trace, null, 2)}
            </pre>
          )}
        </div>
      </div>
    );
  };

  return (
    <div className="flex h-full min-h-0 gap-3 overflow-hidden">
      {/* Left Sidebar: Channels, DMs, Inbox */}
      <aside className="glass-panel flex w-60 shrink-0 flex-col overflow-hidden rounded-2xl p-3">
        <button
          type="button"
          onClick={openInbox}
          className={`flex items-center justify-between rounded-lg px-2.5 py-2 text-xs font-semibold transition ${
            drawer === 'inbox'
              ? 'bg-cyan-500/20 text-cyan-100 ring-1 ring-cyan-400/35'
              : 'text-slate-300 hover:bg-slate-800/70'
          }`}
        >
          <span className="flex items-center gap-2">
            <Inbox className="h-3.5 w-3.5 text-cyan-300" /> Inbox & Approvals
          </span>
          {pendingCount > 0 && (
            <span className="rounded-full bg-amber-500 px-1.5 py-0.5 font-mono text-[10px] font-bold text-slate-950">
              {pendingCount}
            </span>
          )}
        </button>

        <div className="mt-4 flex items-center justify-between px-1">
          <span className="font-mono text-[10px] uppercase tracking-wider text-slate-400">
            Channels
          </span>
          <button
            type="button"
            onClick={() => setDrawer('new-channel')}
            className="rounded p-0.5 text-cyan-300 hover:bg-cyan-500/15"
            title="New channel"
          >
            <Plus className="h-3.5 w-3.5" />
          </button>
        </div>

        <div className="mt-1 space-y-0.5">
          {channels.map((ch) => (
            <div
              key={ch.id}
              className={`group flex items-center justify-between rounded-lg px-2.5 py-1.5 text-xs transition ${
                activeChannelId === ch.id
                  ? 'bg-cyan-500/20 font-semibold text-cyan-100'
                  : 'text-slate-300 hover:bg-slate-800/60'
              }`}
            >
              <button
                type="button"
                onClick={() => setActiveChannelId(ch.id)}
                className="flex flex-1 items-center gap-1.5 truncate text-left"
              >
                <Hash className="h-3.5 w-3.5 shrink-0 text-cyan-400/80" />
                <span className="truncate">{ch.name}</span>
              </button>
              {ch.slug !== 'general' && (
                <button
                  type="button"
                  onClick={() => handleDeleteChannel(ch.id)}
                  className="hidden text-slate-500 hover:text-rose-300 group-hover:block"
                  title="Delete channel"
                >
                  <Trash2 className="h-3 w-3" />
                </button>
              )}
            </div>
          ))}
        </div>

        <div className="mt-4 px-1 font-mono text-[10px] uppercase tracking-wider text-slate-400">
          Direct Messages (12)
        </div>
        <div className="mt-1 flex-1 space-y-0.5 overflow-y-auto pr-1">
          {agents.map((a) => {
            const isActiveDm =
              activeChannel?.kind === 'dm' && activeChannel.dm_agent_name === a.agent_name;
            const color = AGENT_COLORS[a.agent_name] || 'bg-slate-700 text-slate-200 ring-slate-600';
            return (
              <div
                key={a.agent_name}
                className={`group flex items-center justify-between rounded-lg px-2 py-1 text-xs transition ${
                  isActiveDm
                    ? 'bg-cyan-500/20 text-cyan-100'
                    : 'text-slate-300 hover:bg-slate-800/60'
                }`}
              >
                <button
                  type="button"
                  onClick={() => handleOpenDm(a.agent_name)}
                  className="flex min-w-0 flex-1 items-center gap-2 text-left"
                >
                  <span
                    className={`flex h-5 w-5 shrink-0 items-center justify-center rounded font-mono text-[9px] font-bold ring-1 ${color}`}
                  >
                    {agentInitials(a.agent_name)}
                  </span>
                  <span className={`truncate ${a.enabled ? '' : 'line-through opacity-50'}`}>
                    {a.display_name}
                  </span>
                </button>
                <button
                  type="button"
                  onClick={() => openAgentSettings(a)}
                  className="hidden rounded p-0.5 text-slate-500 hover:text-cyan-200 group-hover:block"
                  title="Agent settings & budget"
                >
                  <Settings2 className="h-3 w-3" />
                </button>
              </div>
            );
          })}
          {dms.length > 0 && (
            <div className="mt-2 border-t border-slate-800 pt-1 text-[9px] text-slate-500">
              {dms.length} active DM thread(s)
            </div>
          )}
        </div>
      </aside>

      {/* Center Conversation Pane */}
      <section className="glass-panel flex min-w-0 flex-1 flex-col overflow-hidden rounded-2xl">
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-800/80 px-4 py-3">
          <div className="min-w-0">
            <div className="flex items-center gap-2">
              <span className="text-sm font-semibold tracking-tight text-white">
                {activeChannel
                  ? activeChannel.kind === 'dm'
                    ? `@${activeChannel.dm_agent_name}`
                    : `#${activeChannel.name}`
                  : 'Select a channel'}
              </span>
              {activeChannel && (
                <span className="rounded-full bg-slate-800/80 px-2 py-0.5 font-mono text-[10px] text-slate-400">
                  {activeChannel.members.length} agent(s)
                </span>
              )}
            </div>
            {activeChannel && (
              <p className="truncate text-[11px] text-slate-400">{activeChannel.description}</p>
            )}
          </div>

          <div className="flex items-center gap-2">
            <label className="flex cursor-pointer items-center gap-1.5 rounded-lg border border-slate-800/80 bg-slate-900/80 px-2.5 py-1 font-mono text-[10px] text-cyan-200">
              <input
                type="checkbox"
                checked={useLlm}
                onChange={(e) => setUseLlm(e.target.checked)}
                className="accent-sky-400"
              />
              <Sparkles className="h-3 w-3" /> LLM
            </label>
            {activeChannel?.kind === 'dm' &&
              activeChannel.dm_agent_name &&
              agentMap[activeChannel.dm_agent_name] && (
                <button
                  type="button"
                  onClick={() => openAgentSettings(agentMap[activeChannel.dm_agent_name!])}
                  className="inline-flex items-center gap-1 rounded-lg border border-slate-700/80 px-2.5 py-1 text-[11px] text-cyan-200 hover:bg-cyan-500/15"
                >
                  <Settings2 className="h-3.5 w-3.5" /> Configure
                </button>
              )}
          </div>
        </div>

        {error && (
          <div className="mx-4 mt-2 rounded-lg border border-rose-500/40 bg-rose-950/40 px-3 py-2 text-xs text-rose-200">
            {error}
          </div>
        )}

        <div className="min-h-0 flex-1 space-y-1.5 overflow-y-auto px-4 py-3">
          {messages.length === 0 && (
            <p className="py-10 text-center text-xs text-slate-500">
              No messages yet. Say hello, type <code>@</code> to mention specific agents, or ask
              anything and the smart-router will choose who responds.
            </p>
          )}
          {messages.map((m) => renderMessage(m))}
          <div ref={endRef} />
        </div>

        {lastRouterNote && (
          <div className="mx-4 mb-1 font-mono text-[10px] text-cyan-400/80">
            Router: {lastRouterNote}
          </div>
        )}

        {/* Composer + @mention autocomplete */}
        <div className="relative border-t border-slate-800/80 p-3">
          {mentionSuggestions.length > 0 && (
            <div className="absolute right-3 bottom-16 left-3 z-20 rounded-xl border border-slate-700/90 bg-slate-950/95 p-1.5 shadow-xl">
              <div className="px-2 pb-1 font-mono text-[9px] uppercase text-slate-500">
                Mention an agent
              </div>
              {mentionSuggestions.map((a) => (
                <button
                  key={a.agent_name}
                  type="button"
                  onClick={() => insertMention(a.agent_name)}
                  className="flex w-full items-center justify-between rounded-lg px-2.5 py-1.5 text-left text-xs hover:bg-cyan-500/15"
                >
                  <span className="font-mono text-cyan-200">@{a.agent_name}</span>
                  <span className="truncate text-[11px] text-slate-400">{a.role_title}</span>
                </button>
              ))}
            </div>
          )}

          <form onSubmit={handleSend} className="flex items-center gap-2">
            <input
              value={composer}
              onChange={(e) => setComposer(e.target.value)}
              disabled={!activeChannelId || sending}
              placeholder={
                activeChannel?.kind === 'dm'
                  ? `Message @${activeChannel.dm_agent_name}...`
                  : `Message #${activeChannel?.name || 'channel'}... (type @ to mention agents, or "open calculator")`
              }
              className="h-10 flex-1 rounded-xl border border-slate-700/80 bg-slate-900/90 px-3.5 text-xs text-slate-100 placeholder-slate-500 outline-none focus:border-sky-500"
            />
            <button
              type="submit"
              disabled={!activeChannelId || !composer.trim() || sending}
              className="inline-flex h-10 items-center gap-1.5 rounded-xl bg-sky-500 px-4 text-xs font-semibold text-slate-950 transition hover:bg-sky-400 disabled:opacity-40"
            >
              <Send className="h-3.5 w-3.5" /> {sending ? '…' : 'Send'}
            </button>
          </form>
        </div>
      </section>

      {/* Right Contextual Drawer */}
      {drawer !== 'none' && (
        <aside className="glass-panel flex w-80 shrink-0 flex-col overflow-hidden rounded-2xl p-4">
          <div className="flex items-center justify-between border-b border-slate-800/80 pb-2.5">
            <span className="text-xs font-semibold tracking-tight text-white">
              {drawer === 'thread'
                ? 'Thread'
                : drawer === 'agent-settings'
                ? 'Agent Settings'
                : drawer === 'inbox'
                ? 'Inbox & Alerts'
                : 'New Channel'}
            </span>
            <button
              type="button"
              onClick={() => setDrawer('none')}
              className="rounded p-1 text-slate-400 hover:text-slate-100"
            >
              <X className="h-4 w-4" />
            </button>
          </div>

          {drawer === 'thread' && threadParent && (
            <div className="mt-3 flex min-h-0 flex-1 flex-col">
              <div className="min-h-0 flex-1 space-y-2 overflow-y-auto pr-1">
                {renderMessage(threadParent, true)}
                <div className="border-t border-slate-800 pt-2 font-mono text-[10px] uppercase text-slate-500">
                  {threadReplies.length} replies
                </div>
                {threadReplies.map((r) => renderMessage(r, true))}
              </div>
              <form onSubmit={handleSendThread} className="mt-2 flex gap-2">
                <input
                  value={threadInput}
                  onChange={(e) => setThreadInput(e.target.value)}
                  placeholder="Reply in thread..."
                  className="h-9 flex-1 rounded-lg border border-slate-700/80 bg-slate-900/90 px-2.5 text-xs text-slate-100 outline-none focus:border-sky-500"
                />
                <button
                  type="submit"
                  disabled={sending || !threadInput.trim()}
                  className="rounded-lg bg-cyan-500 px-3 text-xs font-semibold text-slate-950 disabled:opacity-45"
                >
                  Send
                </button>
              </form>
            </div>
          )}

          {drawer === 'agent-settings' && editingAgent && (
            <div className="mt-3 flex-1 space-y-3 overflow-y-auto pr-1 text-xs">
              <div className="flex items-center justify-between">
                <span className="font-mono text-cyan-200">@{editingAgent.agent_name}</span>
                <label className="flex items-center gap-1.5 text-[11px] text-slate-300">
                  <input
                    type="checkbox"
                    checked={editingAgent.enabled}
                    onChange={(e) =>
                      setEditingAgent({ ...editingAgent, enabled: e.target.checked })
                    }
                    className="accent-sky-400"
                  />
                  Enabled
                </label>
              </div>

              <div>
                <label className="font-mono text-[10px] uppercase text-slate-400">Role Title</label>
                <input
                  value={editingAgent.role_title}
                  onChange={(e) =>
                    setEditingAgent({ ...editingAgent, role_title: e.target.value })
                  }
                  className="mt-1 w-full rounded-lg border border-slate-700/80 bg-slate-900/90 px-2.5 py-1.5 text-xs text-slate-100"
                />
              </div>

              <div>
                <label className="font-mono text-[10px] uppercase text-slate-400">
                  Instructions
                </label>
                <textarea
                  rows={4}
                  value={editingAgent.instructions}
                  onChange={(e) =>
                    setEditingAgent({ ...editingAgent, instructions: e.target.value })
                  }
                  className="mt-1 w-full rounded-lg border border-slate-700/80 bg-slate-900/90 px-2.5 py-1.5 text-xs text-slate-100"
                />
              </div>

              <div>
                <label className="font-mono text-[10px] uppercase text-slate-400">Provider</label>
                <select
                  value={editingAgent.preferred_provider}
                  onChange={(e) =>
                    setEditingAgent({ ...editingAgent, preferred_provider: e.target.value })
                  }
                  className="mt-1 w-full rounded-lg border border-slate-700/80 bg-slate-900/90 px-2.5 py-1.5 text-xs text-slate-100"
                >
                  <option value="auto">Auto (Default Configured)</option>
                  <option value="gemini">Gemini</option>
                  <option value="openrouter">OpenRouter</option>
                  <option value="openai">OpenAI</option>
                  <option value="john-pc">Local Ollama (john-pc)</option>
                  <option value="local_status">Offline Specialist Only</option>
                </select>
              </div>

              <div>
                <div className="flex items-center justify-between font-mono text-[10px] uppercase text-slate-400">
                  <span>Monthly Budget (USD)</span>
                  <span>
                    ${editingAgent.spent_usd.toFixed(4)} / ${editingAgent.monthly_budget_usd.toFixed(2)}
                  </span>
                </div>
                <input
                  type="number"
                  min={0}
                  step={0.5}
                  value={editingAgent.monthly_budget_usd}
                  onChange={(e) =>
                    setEditingAgent({
                      ...editingAgent,
                      monthly_budget_usd: Number(e.target.value) || 0,
                    })
                  }
                  className="mt-1 w-full rounded-lg border border-slate-700/80 bg-slate-900/90 px-2.5 py-1.5 text-xs text-slate-100"
                />
                <div className="mt-1.5 h-1.5 overflow-hidden rounded-full bg-slate-800">
                  <div
                    className={`h-full ${
                      editingAgent.budget_exceeded ? 'bg-rose-400' : 'bg-cyan-400'
                    }`}
                    style={{
                      width: `${Math.min(
                        100,
                        editingAgent.monthly_budget_usd > 0
                          ? (editingAgent.spent_usd / editingAgent.monthly_budget_usd) * 100
                          : 0
                      )}%`,
                    }}
                  />
                </div>
              </div>

              <button
                type="button"
                disabled={savingProfile}
                onClick={saveAgentSettings}
                className="w-full rounded-xl bg-sky-500 py-2 text-xs font-semibold text-slate-950 transition hover:bg-sky-400 disabled:opacity-50"
              >
                {savingProfile ? 'Saving…' : 'Save Agent Profile'}
              </button>
            </div>
          )}

          {drawer === 'inbox' && (
            <div className="mt-3 flex-1 space-y-3 overflow-y-auto pr-1 text-xs">
              <div>
                <div className="font-mono text-[10px] uppercase text-amber-300">
                  Pending Approvals ({inbox?.pending_approvals.length ?? 0})
                </div>
                <div className="mt-1.5 space-y-2">
                  {(inbox?.pending_approvals.length ?? 0) === 0 && (
                    <p className="text-[11px] text-slate-500">All clear — no pending approvals.</p>
                  )}
                  {inbox?.pending_approvals.map((a) => (
                    <div
                      key={a.id}
                      className="rounded-xl border border-amber-400/35 bg-amber-950/20 p-2.5"
                    >
                      <div className="font-semibold text-amber-200">{a.action_title}</div>
                      <div className="mt-0.5 text-[10px] text-slate-300">{a.action_details}</div>
                      <div className="mt-2 flex gap-2">
                        <button
                          type="button"
                          onClick={() => handleDecideApproval(a, true)}
                          className="rounded bg-emerald-500/25 px-2.5 py-1 text-[10px] font-semibold text-emerald-200"
                        >
                          Approve
                        </button>
                        <button
                          type="button"
                          onClick={() => handleDecideApproval(a, false)}
                          className="rounded bg-rose-500/20 px-2.5 py-1 text-[10px] font-semibold text-rose-200"
                        >
                          Decline
                        </button>
                      </div>
                    </div>
                  ))}
                </div>
              </div>

              <div>
                <div className="font-mono text-[10px] uppercase text-rose-300">
                  Security & Policy Alerts ({inbox?.security_alerts.length ?? 0})
                </div>
                <div className="mt-1.5 space-y-1.5">
                  {(inbox?.security_alerts.length ?? 0) === 0 && (
                    <p className="text-[11px] text-slate-500">No security alerts.</p>
                  )}
                  {inbox?.security_alerts.map((s) => (
                    <div
                      key={s.id}
                      className="rounded-lg border border-rose-500/25 bg-rose-950/20 p-2 text-[11px] text-rose-100"
                    >
                      <div className="font-mono text-[9px] uppercase text-rose-300">
                        {s.routed_by}
                      </div>
                      <div className="mt-0.5 line-clamp-3">{s.content}</div>
                    </div>
                  ))}
                </div>
              </div>
            </div>
          )}

          {drawer === 'new-channel' && (
            <form onSubmit={handleCreateChannel} className="mt-3 flex-1 space-y-3 overflow-y-auto text-xs">
              <div>
                <label className="font-mono text-[10px] uppercase text-slate-400">
                  Channel Name
                </label>
                <input
                  value={newChName}
                  onChange={(e) => setNewChName(e.target.value)}
                  placeholder="e.g. telugu-study"
                  className="mt-1 w-full rounded-lg border border-slate-700/80 bg-slate-900/90 px-2.5 py-1.5 text-xs text-slate-100"
                />
              </div>
              <div>
                <label className="font-mono text-[10px] uppercase text-slate-400">
                  Description
                </label>
                <input
                  value={newChDesc}
                  onChange={(e) => setNewChDesc(e.target.value)}
                  placeholder="What do these agents collaborate on?"
                  className="mt-1 w-full rounded-lg border border-slate-700/80 bg-slate-900/90 px-2.5 py-1.5 text-xs text-slate-100"
                />
              </div>
              <div>
                <div className="font-mono text-[10px] uppercase text-slate-400">Members</div>
                <div className="mt-1.5 grid grid-cols-2 gap-1.5">
                  {agents.map((a) => {
                    const checked = newChMembers.includes(a.agent_name);
                    return (
                      <label
                        key={a.agent_name}
                        className={`flex cursor-pointer items-center gap-1.5 rounded-lg border px-2 py-1 text-[10px] ${
                          checked
                            ? 'border-cyan-400/50 bg-cyan-500/15 text-cyan-100'
                            : 'border-slate-800 bg-slate-900/65 text-slate-400'
                        }`}
                      >
                        <input
                          type="checkbox"
                          checked={checked}
                          onChange={() =>
                            setNewChMembers((prev) =>
                              prev.includes(a.agent_name)
                                ? prev.filter((x) => x !== a.agent_name)
                                : [...prev, a.agent_name]
                            )
                          }
                          className="accent-sky-400"
                        />
                        {a.agent_name}
                      </label>
                    );
                  })}
                </div>
              </div>
              <button
                type="submit"
                disabled={!newChName.trim()}
                className="w-full rounded-xl bg-sky-500 py-2 text-xs font-semibold text-slate-950 transition hover:bg-sky-400 disabled:opacity-40"
              >
                Create Channel
              </button>
            </form>
          )}
        </aside>
      )}
    </div>
  );
}
