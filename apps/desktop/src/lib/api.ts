import type {
  AgentChatApproval,
  AgentChatBootstrap,
  AgentChatChannel,
  AgentChatInbox,
  AgentChatMessage,
  AgentChatProfile,
  AgentChatSendResponse,
  AgentDescriptor,
  AgentRoutine,
  AgentRunRecord,
  AgentRunResult,
  AIModeId,
  AIModeSpec,
  AuditLogEntry,
  AutonomousRunResult,
  ConversationDetail,
  ConversationSummary,
  HealthInfo,
  KgEntity,
  KgGraph,
  KgRelation,
  LanguagePref,
  LanguageSettings,
  MemoryItem,
  ProviderInfo,
  ProviderTestResult,
  SystemStatus,
  TaskItem,
  TokenResponse,
  ToolsResponse,
  UserProfile,
} from '../types';

const TOKEN_STORAGE_KEY = 'john_ai_tokens';
const API_URL_STORAGE_KEY = 'john_ai_api_url';

export const DEFAULT_API_URL =
  import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000';

export function getApiBaseUrl(): string {
  return localStorage.getItem(API_URL_STORAGE_KEY) || DEFAULT_API_URL;
}

export function setApiBaseUrl(url: string): void {
  const cleaned = url.trim().replace(/\/+$/, '');
  if (cleaned) {
    localStorage.setItem(API_URL_STORAGE_KEY, cleaned);
  }
}

interface StoredTokens {
  access_token: string;
  refresh_token: string;
}

export function getStoredTokens(): StoredTokens | null {
  try {
    const raw = localStorage.getItem(TOKEN_STORAGE_KEY);
    if (!raw) return null;
    return JSON.parse(raw) as StoredTokens;
  } catch {
    return null;
  }
}

export function saveTokens(tokens: StoredTokens | null): void {
  if (!tokens) {
    localStorage.removeItem(TOKEN_STORAGE_KEY);
  } else {
    localStorage.setItem(TOKEN_STORAGE_KEY, JSON.stringify(tokens));
  }
}

export class ApiError extends Error {
  status: number;
  constructor(message: string, status: number) {
    super(message);
    this.status = status;
  }
}

async function rawRequest<T>(
  path: string,
  options: RequestInit = {},
  retry = true
): Promise<T> {
  const baseUrl = getApiBaseUrl();
  const tokens = getStoredTokens();
  const headers: Record<string, string> = {
    ...(options.headers as Record<string, string> | undefined),
  };

  if (options.body && !headers['Content-Type']) {
    headers['Content-Type'] = 'application/json';
  }
  if (tokens?.access_token) {
    headers.Authorization = `Bearer ${tokens.access_token}`;
  }

  const response = await fetch(`${baseUrl}/api/v1${path}`, {
    ...options,
    headers,
  });

  if (response.status === 401 && retry && tokens?.refresh_token && !path.startsWith('/auth/')) {
    const refreshed = await tryRefreshToken(tokens.refresh_token);
    if (refreshed) {
      return rawRequest<T>(path, options, false);
    }
  }

  if (!response.ok) {
    let detail = `Request failed (${response.status})`;
    try {
      const data = await response.json();
      if (data?.detail) detail = typeof data.detail === 'string' ? data.detail : JSON.stringify(data.detail);
    } catch {
      // keep fallback message
    }
    throw new ApiError(detail, response.status);
  }

  return (await response.json()) as T;
}

async function tryRefreshToken(refreshToken: string): Promise<boolean> {
  try {
    const baseUrl = getApiBaseUrl();
    const res = await fetch(`${baseUrl}/api/v1/auth/refresh`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ refresh_token: refreshToken, device_name: 'desktop' }),
    });
    if (!res.ok) {
      saveTokens(null);
      return false;
    }
    const data = (await res.json()) as TokenResponse;
    saveTokens({
      access_token: data.access_token,
      refresh_token: data.refresh_token,
    });
    return true;
  } catch {
    return false;
  }
}

export const api = {
  health: () => rawRequest<HealthInfo>('/health', {}, false),
  modes: () => rawRequest<{ modes: AIModeSpec[] }>('/modes', {}, false),
  languageSettings: () => rawRequest<LanguageSettings>('/language'),
  setLanguagePreference: (preferred_language: LanguagePref) =>
    rawRequest<{ preferred_language: LanguagePref }>('/language', {
      method: 'PUT',
      body: JSON.stringify({ preferred_language }),
    }),
  setModePreference: (default_mode: AIModeId) =>
    rawRequest<{ default_mode: AIModeId }>('/modes/preference', {
      method: 'PUT',
      body: JSON.stringify({ default_mode }),
    }),
  providers: () => rawRequest<ProviderInfo[]>('/providers'),
  toggleProvider: (providerId: string, enabled: boolean) =>
    rawRequest<ProviderInfo>(`/providers/${encodeURIComponent(providerId)}/toggle`, {
      method: 'POST',
      body: JSON.stringify({ enabled }),
    }),
  testProvider: (providerId: string, model?: string) =>
    rawRequest<ProviderTestResult>(`/providers/${encodeURIComponent(providerId)}/test`, {
      method: 'POST',
      body: JSON.stringify({ model: model ?? null }),
    }),

  register: async (email: string, password: string, full_name: string) => {
    const data = await rawRequest<TokenResponse>(
      '/auth/register',
      {
        method: 'POST',
        body: JSON.stringify({ email, password, full_name, device_name: 'windows-desktop' }),
      },
      false
    );
    saveTokens({ access_token: data.access_token, refresh_token: data.refresh_token });
    return data;
  },

  login: async (email: string, password: string) => {
    const data = await rawRequest<TokenResponse>(
      '/auth/login',
      {
        method: 'POST',
        body: JSON.stringify({ email, password, device_name: 'windows-desktop' }),
      },
      false
    );
    saveTokens({ access_token: data.access_token, refresh_token: data.refresh_token });
    return data;
  },

  googleLogin: async (credential: string) => {
    const data = await rawRequest<TokenResponse>(
      '/auth/google',
      {
        method: 'POST',
        body: JSON.stringify({ credential, device_name: 'windows-desktop' }),
      },
      false
    );
    saveTokens({ access_token: data.access_token, refresh_token: data.refresh_token });
    return data;
  },

  logout: async () => {
    const tokens = getStoredTokens();
    try {
      await rawRequest('/auth/logout', {
        method: 'POST',
        body: JSON.stringify({ refresh_token: tokens?.refresh_token ?? null }),
      });
    } finally {
      saveTokens(null);
    }
  },

  me: () => rawRequest<UserProfile>('/auth/me'),

  listConversations: () => rawRequest<ConversationSummary[]>('/conversations'),
  createConversation: (title: string, provider: string, model?: string) =>
    rawRequest<ConversationSummary>('/conversations', {
      method: 'POST',
      body: JSON.stringify({ title, provider, model }),
    }),
  getConversation: (id: number) => rawRequest<ConversationDetail>(`/conversations/${id}`),
  deleteConversation: (id: number) =>
    rawRequest<{ deleted: boolean }>(`/conversations/${id}`, { method: 'DELETE' }),

  streamChat: async (
    payload: {
      conversation_id: number | null;
      message: string;
      provider: string;
      model?: string;
      mode?: AIModeId;
      language?: LanguagePref;
    },
    handlers: {
      onMeta?: (meta: {
        conversation_id: number;
        provider: string;
        model: string;
        mode?: string;
        detected_language?: string;
      }) => void;
      onDelta: (chunk: string) => void;
      onDone?: (done: {
        conversation_id: number;
        provider: string;
        model: string;
        mode?: string;
        detected_language?: string;
      }) => void;
    },
    signal?: AbortSignal
  ) => {
    const baseUrl = getApiBaseUrl();
    const tokens = getStoredTokens();
    const response = await fetch(`${baseUrl}/api/v1/chat/stream`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        ...(tokens?.access_token ? { Authorization: `Bearer ${tokens.access_token}` } : {}),
      },
      body: JSON.stringify(payload),
      signal,
    });

    if (!response.ok || !response.body) {
      let detail = `Chat request failed (${response.status})`;
      try {
        const err = await response.json();
        if (err?.detail) detail = err.detail;
      } catch {
        // ignore
      }
      throw new ApiError(detail, response.status);
    }

    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let buffer = '';

    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      const lines = buffer.split('\n\n');
      buffer = lines.pop() || '';
      for (const block of lines) {
        const line = block.trim();
        if (!line.startsWith('data:')) continue;
        const jsonStr = line.slice(5).trim();
        if (!jsonStr) continue;
        const event = JSON.parse(jsonStr);
        if (event.type === 'meta') handlers.onMeta?.(event);
        else if (event.type === 'delta') handlers.onDelta(event.content);
        else if (event.type === 'done') handlers.onDone?.(event);
        else if (event.type === 'error') throw new ApiError(event.detail || 'Stream error', 500);
      }
    }
  },

  listMemories: (q?: string, category?: string) => {
    const params = new URLSearchParams();
    if (q) params.set('q', q);
    if (category && category !== 'all') params.set('category', category);
    const qs = params.toString();
    return rawRequest<MemoryItem[]>(`/memory${qs ? `?${qs}` : ''}`);
  },
  createMemory: (item: {
    category: MemoryItem['category'];
    title: string;
    content: string;
    tags: string[];
  }) =>
    rawRequest<MemoryItem>('/memory', {
      method: 'POST',
      body: JSON.stringify(item),
    }),
  deleteMemory: (id: number) =>
    rawRequest<{ deleted: boolean }>(`/memory/${id}`, { method: 'DELETE' }),
  exportMemories: () => rawRequest<Record<string, unknown>>('/memory/export'),

  listTasks: () => rawRequest<TaskItem[]>('/tasks'),
  createTask: (item: { title: string; priority: TaskItem['priority']; due_date?: string | null }) =>
    rawRequest<TaskItem>('/tasks', {
      method: 'POST',
      body: JSON.stringify(item),
    }),
  updateTask: (id: number, patch: Partial<Pick<TaskItem, 'title' | 'priority' | 'completed'>>) =>
    rawRequest<TaskItem>(`/tasks/${id}`, {
      method: 'PATCH',
      body: JSON.stringify(patch),
    }),
  deleteTask: (id: number) =>
    rawRequest<{ deleted: boolean }>(`/tasks/${id}`, { method: 'DELETE' }),

  listTools: () => rawRequest<ToolsResponse>('/tools'),
  setEmergencyStop: (active: boolean) =>
    rawRequest<{ emergency_stop_active: boolean }>('/tools/emergency-stop', {
      method: 'POST',
      body: JSON.stringify({ active }),
    }),
  executeTool: (name: string, params: Record<string, unknown> = {}, confirmed = false) =>
    rawRequest<{ tool: string; status: string; result: Record<string, unknown> }>(
      '/tools/execute',
      {
        method: 'POST',
        body: JSON.stringify({ name, params, confirmed }),
      }
    ),

  systemStatus: () => rawRequest<SystemStatus>('/system/status'),
  auditLogs: (limit = 40) => rawRequest<AuditLogEntry[]>(`/audit?limit=${limit}`),

  listAgents: () => rawRequest<{ count: number; agents: AgentDescriptor[] }>('/agents'),
  listAgentRuns: (limit = 25) =>
    rawRequest<{ runs: AgentRunRecord[]; metrics: Array<Record<string, unknown>> }>(
      `/agents/runs?limit=${limit}`
    ),
  runAgent: (name: string, message: string, metadata: Record<string, unknown> = {}) =>
    rawRequest<AgentRunResult>(`/agents/${encodeURIComponent(name)}/run`, {
      method: 'POST',
      body: JSON.stringify({ message, metadata }),
    }),

  visionStatus: () => rawRequest<Record<string, unknown>>('/vision/status', {}, false),
  analyzeVision: async (
    file: File,
    prompt: string,
    language: LanguagePref = 'auto',
    useCloud = true
  ): Promise<{
    kind: string;
    filename: string;
    engine: string;
    detected_language: string;
    analysis: string;
    ocr_text?: string;
  }> => {
    const baseUrl = getApiBaseUrl();
    const tokens = getStoredTokens();
    const form = new FormData();
    form.append('file', file);
    form.append('prompt', prompt || 'Describe and summarize this upload accurately.');
    form.append('language', language);
    form.append('use_cloud', String(useCloud));

    const res = await fetch(`${baseUrl}/api/v1/vision/analyze`, {
      method: 'POST',
      headers: tokens?.access_token ? { Authorization: `Bearer ${tokens.access_token}` } : undefined,
      body: form,
    });
    if (!res.ok) {
      let detail = `Vision upload failed (${res.status})`;
      try {
        const err = await res.json();
        if (err?.detail) detail = String(err.detail);
      } catch {
        // ignore
      }
      throw new ApiError(detail, res.status);
    }
    return res.json();
  },

  pcStatus: () => rawRequest<Record<string, unknown>>('/pc/status'),
  pcSetMode: (mode: 'auto' | 'offline' | 'online') =>
    rawRequest<{ mode: string }>('/pc/mode', {
      method: 'POST',
      body: JSON.stringify({ mode }),
    }),
  pcChat: (message: string) =>
    rawRequest<{
      message: string;
      reply: string;
      backend: string;
      mode: string;
      audit: Array<Record<string, unknown>>;
    }>('/pc/chat', {
      method: 'POST',
      body: JSON.stringify({ message }),
    }),
  pcApprovals: () => rawRequest<Array<{ id: string; prompt: string }>>('/pc/approvals'),
  pcDecideApproval: (id: string, approved: boolean) =>
    rawRequest<{ id: string; approved: boolean }>(`/pc/approvals/${encodeURIComponent(id)}`, {
      method: 'POST',
      body: JSON.stringify({ approved }),
    }),
  pcAudit: (limit = 20) =>
    rawRequest<Array<Record<string, unknown>>>(`/pc/audit?limit=${limit}`),
  pcPendingKnowledge: () =>
    rawRequest<Array<{ id: number; title: string; url: string; fetched_at: string }>>(
      '/pc/knowledge/pending'
    ),
  pcApproveAllKnowledge: () =>
    rawRequest<{ approved: number }>('/pc/knowledge/approve-all', { method: 'POST' }),
  pcSpeak: (text: string) =>
    rawRequest<{ spoken: boolean }>('/pc/voice/speak', {
      method: 'POST',
      body: JSON.stringify({ text }),
    }),
  pcGpu: () =>
    rawRequest<{
      gpu: {
        available: boolean;
        name?: string;
        utilization_gpu_percent?: number;
        memory_used_mb?: number;
        memory_total_mb?: number;
        memory_free_mb?: number;
        memory_percent?: number;
        temperature_c?: number;
        driver_version?: string;
      };
      ollama_online: boolean;
      loaded_models: Array<{
        name: string;
        size_mb: number;
        vram_mb: number;
        gpu_offload_percent: number;
      }>;
    }>('/pc/gpu'),
  pcStartOllama: () =>
    rawRequest<{
      started: boolean;
      already_running: boolean;
      ollama_online: boolean;
      loaded_models: Array<{
        name: string;
        size_mb: number;
        vram_mb: number;
        gpu_offload_percent: number;
      }>;
    }>('/pc/ollama/start', { method: 'POST' }),
  pcRunUpdate: (includeWeb = true) =>
    rawRequest<{
      started: boolean;
      already_running: boolean;
      update_status: Record<string, unknown>;
    }>('/pc/update/run', {
      method: 'POST',
      body: JSON.stringify({ include_web: includeWeb }),
    }),
  pcUpdateSchedule: () =>
    rawRequest<{
      exists: boolean;
      enabled: boolean;
      state: string;
      next_run: string | null;
      last_run?: string | null;
      last_result?: number | null;
    }>('/pc/update/schedule'),
  pcSetUpdateSchedule: (enabled: boolean) =>
    rawRequest<{
      exists: boolean;
      enabled: boolean;
      state: string;
      next_run: string | null;
    }>('/pc/update/schedule', {
      method: 'POST',
      body: JSON.stringify({ enabled }),
    }),
  getPcWebSocketUrl: (): string | null => {
    const tokens = getStoredTokens();
    if (!tokens?.access_token) return null;
    const base = getApiBaseUrl();
    const wsBase = base.replace(/^http/i, 'ws');
    return `${wsBase}/api/v1/pc/ws?token=${encodeURIComponent(tokens.access_token)}`;
  },

  agentChatBootstrap: () => rawRequest<AgentChatBootstrap>('/agent-chat/bootstrap'),
  agentChatCreateChannel: (payload: { name: string; description: string; members: string[] }) =>
    rawRequest<AgentChatChannel>('/agent-chat/channels', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  agentChatDeleteChannel: (channelId: number) =>
    rawRequest<{ deleted: boolean; id: number }>(`/agent-chat/channels/${channelId}`, {
      method: 'DELETE',
    }),
  agentChatOpenDm: (agentName: string) =>
    rawRequest<AgentChatChannel>(`/agent-chat/dm/${encodeURIComponent(agentName)}`, {
      method: 'POST',
    }),
  agentChatMessages: (channelId: number) =>
    rawRequest<{ channel: AgentChatChannel; messages: AgentChatMessage[] }>(
      `/agent-chat/channels/${channelId}/messages`
    ),
  agentChatThread: (messageId: number) =>
    rawRequest<{ parent: AgentChatMessage; replies: AgentChatMessage[] }>(
      `/agent-chat/messages/${messageId}/thread`
    ),
  agentChatSendMessage: (
    channelId: number,
    content: string,
    parentMessageId?: number | null,
    useLlm = true
  ) =>
    rawRequest<AgentChatSendResponse>(`/agent-chat/channels/${channelId}/messages`, {
      method: 'POST',
      body: JSON.stringify({
        content,
        parent_message_id: parentMessageId ?? null,
        use_llm: useLlm,
      }),
    }),
  agentChatUpdateProfile: (
    agentName: string,
    payload: Partial<{
      role_title: string;
      instructions: string;
      preferred_provider: string;
      preferred_model: string;
      monthly_budget_usd: number;
      enabled: boolean;
    }>
  ) =>
    rawRequest<AgentChatProfile>(`/agent-chat/agents/${encodeURIComponent(agentName)}/profile`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    }),
  agentChatDecideApproval: (approvalId: number, approved: boolean, note = '') =>
    rawRequest<AgentChatApproval>(`/agent-chat/approvals/${approvalId}/decide`, {
      method: 'POST',
      body: JSON.stringify({ approved, note }),
    }),
  agentChatInbox: () => rawRequest<AgentChatInbox>('/agent-chat/inbox'),

  intelligenceSolve: (goal: string, useLlm = true) =>
    rawRequest<AutonomousRunResult>('/intelligence/solve', {
      method: 'POST',
      body: JSON.stringify({ goal, use_llm: useLlm }),
    }),
  intelligenceRuns: (limit = 15) =>
    rawRequest<{ runs: AutonomousRunResult[] }>(`/intelligence/runs?limit=${limit}`),

  kgGraph: () => rawRequest<KgGraph>('/kg/graph'),
  kgRecall: (q: string) =>
    rawRequest<{ query: string; count: number; facts: string[] }>(
      `/kg/recall?q=${encodeURIComponent(q)}`
    ),
  kgCreateEntity: (payload: {
    name: string;
    entity_type: KgEntity['entity_type'];
    summary: string;
  }) =>
    rawRequest<KgEntity>('/kg/entities', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  kgDeleteEntity: (id: number) =>
    rawRequest<{ deleted: boolean; id: number }>(`/kg/entities/${id}`, { method: 'DELETE' }),
  kgCreateRelation: (payload: {
    source_id: number;
    relation: string;
    target_id: number;
    note?: string;
  }) =>
    rawRequest<KgRelation>('/kg/relations', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  kgDeleteRelation: (id: number) =>
    rawRequest<{ deleted: boolean; id: number }>(`/kg/relations/${id}`, { method: 'DELETE' }),

  listRoutines: () => rawRequest<{ routines: AgentRoutine[] }>('/routines'),
  createRoutine: (payload: {
    name: string;
    channel_slug: string;
    agent_name: string;
    prompt: string;
    cadence: AgentRoutine['cadence'];
    interval_hours: number;
    enabled: boolean;
  }) =>
    rawRequest<AgentRoutine>('/routines', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  updateRoutine: (
    id: number,
    payload: Partial<{ enabled: boolean; cadence: AgentRoutine['cadence']; interval_hours: number }>
  ) =>
    rawRequest<AgentRoutine>(`/routines/${id}`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    }),
  deleteRoutine: (id: number) =>
    rawRequest<{ deleted: boolean; id: number }>(`/routines/${id}`, { method: 'DELETE' }),
  runRoutineNow: (id: number) =>
    rawRequest<{ routine: AgentRoutine; posted_message_id: number | null; output_summary: string }>(
      `/routines/${id}/run`,
      { method: 'POST' }
    ),

  researchFetch: (url: string, saveToKg = false) =>
    rawRequest<{
      url: string;
      title: string;
      content_type: string;
      size_bytes: number;
      char_count: number;
      untrusted_notice: string;
      markdown: string;
      saved_kg_entity_id: number | null;
    }>('/research/fetch', {
      method: 'POST',
      body: JSON.stringify({ url, save_to_kg: saveToKg }),
    }),

  mcpStatus: () =>
    rawRequest<{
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
    }>('/mcp/status'),
  mcpAddServer: (payload: {
    name: string;
    transport: 'stdio' | 'streamable_http';
    command_or_url: string;
    args: string[];
  }) =>
    rawRequest<{ id: number; name: string }>('/mcp/servers', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  mcpDeleteServer: (id: number) =>
    rawRequest<{ deleted: boolean; id: number }>(`/mcp/servers/${id}`, { method: 'DELETE' }),
  mcpDiscoverTools: (id: number) =>
    rawRequest<{
      server: { id: number; name: string; last_status: string; last_tool_count: number };
      tools: Array<{ name: string; description: string }>;
    }>(`/mcp/servers/${id}/discover`, { method: 'POST' }),
  mcpCallTool: (
    id: number,
    toolName: string,
    argsObj: Record<string, unknown>,
    confirmed: boolean
  ) =>
    rawRequest<{
      server: string;
      tool: string;
      content: Array<{ type: string; text: string }>;
    }>(`/mcp/servers/${id}/call`, {
      method: 'POST',
      body: JSON.stringify({ tool_name: toolName, arguments: argsObj, confirmed }),
    }),
  mcpCatalog: (category = 'all', q = '') =>
    rawRequest<{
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
    }>(
      `/mcp/catalog?category=${encodeURIComponent(category)}&q=${encodeURIComponent(q)}`
    ),
  mcpDiscoverGithub: (payload: {
    query: string;
    limit: number;
    save_to_kg: boolean;
    post_to_chat: boolean;
  }) =>
    rawRequest<{
      query: string;
      total_github_matches: number;
      added: number;
      updated: number;
      learned_count: number;
      untrusted_notice: string;
    }>('/mcp/discover-github', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  mcpRegisterCatalogEntry: (catalogId: number) =>
    rawRequest<{ id: number; name: string }>(`/mcp/catalog/${catalogId}/register`, {
      method: 'POST',
    }),
};
