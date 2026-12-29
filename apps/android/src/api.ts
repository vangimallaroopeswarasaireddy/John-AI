import * as SecureStore from 'expo-secure-store';

export type AIModeId =
  | 'auto'
  | 'fast'
  | 'thinking'
  | 'research'
  | 'coding'
  | 'voice'
  | 'vision'
  | 'learning'
  | 'agent'
  | 'offline';

export type LanguagePref = 'auto' | 'en' | 'te' | 'te-en' | 'te-roman';

export interface UserProfile {
  id: number;
  email: string;
  full_name: string;
  is_active: boolean;
  created_at: string;
}

export interface TokenResponse {
  access_token: string;
  refresh_token: string;
  token_type: 'bearer';
  expires_in: number;
  user: UserProfile;
}

export interface HealthInfo {
  status: string;
  service: string;
  environment: string;
  password_hash_backend: string;
  default_provider: string;
  configured_cloud_providers: string[];
  google_auth_configured?: boolean;
  google_client_id?: string;
}

export interface AIModeSpec {
  id: AIModeId;
  label: string;
  description: string;
}

export interface ChatResponse {
  conversation_id: number;
  user_message: { id: number; role: string; content: string };
  assistant_message: { id: number; role: string; content: string; provider?: string | null };
  provider: string;
  model: string;
  mode: string;
  detected_language: string;
}

export interface TaskItem {
  id: number;
  title: string;
  priority: 'low' | 'medium' | 'high';
  completed: boolean;
}

export interface NoteItem {
  id: number;
  title: string;
  content: string;
}

export interface MemoryItem {
  id: number;
  category: 'preference' | 'project' | 'personal' | 'fact';
  title: string;
  content: string;
  tags: string[];
}

export interface DeviceItem {
  id: number;
  name: string;
  platform: string;
  last_seen_at: string;
}

export interface AgentDescriptor {
  name: string;
  role: string;
  description: string;
  timeout_seconds: number;
}

export interface AgentRunResult {
  run_id: string;
  agent_name: string;
  status: string;
  summary: string;
  data: Record<string, unknown>;
}

const TOKEN_STORE_KEY = 'john_ai_tokens_v2';
const DEFAULT_API_BASE = 'http://10.0.2.2:8000';

export const DEFAULT_ANDROID_API_URL = DEFAULT_API_BASE;

interface StoredTokens {
  access_token: string;
  refresh_token: string;
}

let memoryTokens: StoredTokens | null = null;

export async function loadStoredTokens(): Promise<StoredTokens | null> {
  try {
    const raw = await SecureStore.getItemAsync(TOKEN_STORE_KEY);
    if (!raw) return memoryTokens;
    memoryTokens = JSON.parse(raw) as StoredTokens;
    return memoryTokens;
  } catch {
    return memoryTokens;
  }
}

export async function saveTokens(tokens: StoredTokens | null): Promise<void> {
  memoryTokens = tokens;
  try {
    if (!tokens) {
      await SecureStore.deleteItemAsync(TOKEN_STORE_KEY);
    } else {
      await SecureStore.setItemAsync(TOKEN_STORE_KEY, JSON.stringify(tokens));
    }
  } catch {
    // fallback stays in memory if SecureStore is unavailable in environment
  }
}

function normalizeApiPrefix(baseUrl: string): string {
  const cleaned = baseUrl.trim().replace(/\/+$/, '');
  return cleaned.endsWith('/api/v1') ? cleaned : `${cleaned}/api/v1`;
}

async function tryRefresh(baseUrl: string, refreshToken: string): Promise<boolean> {
  try {
    const res = await fetch(`${normalizeApiPrefix(baseUrl)}/auth/refresh`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ refresh_token: refreshToken, device_name: 'android' }),
    });
    if (!res.ok) {
      await saveTokens(null);
      return false;
    }
    const data = (await res.json()) as TokenResponse;
    await saveTokens({ access_token: data.access_token, refresh_token: data.refresh_token });
    return true;
  } catch {
    return false;
  }
}

async function request<T>(
  baseUrl: string,
  path: string,
  opts: RequestInit = {},
  retry = true
): Promise<T> {
  const tokens = memoryTokens ?? (await loadStoredTokens());
  const headers: Record<string, string> = {
    ...(opts.headers as Record<string, string> | undefined),
  };
  if (opts.body && !headers['Content-Type']) {
    headers['Content-Type'] = 'application/json';
  }
  if (tokens?.access_token) {
    headers.Authorization = `Bearer ${tokens.access_token}`;
  }

  const res = await fetch(`${normalizeApiPrefix(baseUrl)}${path}`, {
    ...opts,
    headers,
  });

  if (res.status === 401 && retry && tokens?.refresh_token && !path.startsWith('/auth/')) {
    const ok = await tryRefresh(baseUrl, tokens.refresh_token);
    if (ok) {
      return request<T>(baseUrl, path, opts, false);
    }
  }

  if (!res.ok) {
    const data = (await res.json().catch(() => ({}))) as { detail?: unknown };
    const detail = typeof data.detail === 'string' ? data.detail : `HTTP ${res.status}`;
    throw new Error(detail);
  }
  return (await res.json()) as T;
}

export const mobileApi = {
  health: (baseUrl: string) => request<HealthInfo>(baseUrl, '/health', {}, false),
  modes: (baseUrl: string) => request<{ modes: AIModeSpec[] }>(baseUrl, '/modes', {}, false),

  googleLogin: async (baseUrl: string, credential: string) => {
    const data = await request<TokenResponse>(
      baseUrl,
      '/auth/google',
      {
        method: 'POST',
        body: JSON.stringify({ credential, device_name: 'android' }),
      },
      false
    );
    await saveTokens({ access_token: data.access_token, refresh_token: data.refresh_token });
    return data;
  },

  me: (baseUrl: string) => request<UserProfile>(baseUrl, '/auth/me'),

  logout: async (baseUrl: string) => {
    const tokens = memoryTokens ?? (await loadStoredTokens());
    try {
      await request(baseUrl, '/auth/logout', {
        method: 'POST',
        body: JSON.stringify({ refresh_token: tokens?.refresh_token ?? null }),
      });
    } finally {
      await saveTokens(null);
    }
  },

  chat: (
    baseUrl: string,
    payload: {
      message: string;
      conversation_id?: number | null;
      mode?: AIModeId;
      language?: LanguagePref;
      provider?: string;
    }
  ) =>
    request<ChatResponse>(baseUrl, '/chat', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  setLanguage: (baseUrl: string, preferred_language: LanguagePref) =>
    request<{ preferred_language: LanguagePref }>(baseUrl, '/language', {
      method: 'PUT',
      body: JSON.stringify({ preferred_language }),
    }),

  listTasks: (baseUrl: string) => request<TaskItem[]>(baseUrl, '/tasks'),
  createTask: (baseUrl: string, title: string, priority: TaskItem['priority'] = 'medium') =>
    request<TaskItem>(baseUrl, '/tasks', {
      method: 'POST',
      body: JSON.stringify({ title, priority }),
    }),
  toggleTask: (baseUrl: string, id: number, completed: boolean) =>
    request<TaskItem>(baseUrl, `/tasks/${id}`, {
      method: 'PATCH',
      body: JSON.stringify({ completed }),
    }),

  listNotes: (baseUrl: string) => request<NoteItem[]>(baseUrl, '/notes'),
  createNote: (baseUrl: string, title: string, content: string) =>
    request<NoteItem>(baseUrl, '/notes', {
      method: 'POST',
      body: JSON.stringify({ title, content }),
    }),

  listMemories: (baseUrl: string) => request<MemoryItem[]>(baseUrl, '/memory'),
  createMemory: (
    baseUrl: string,
    item: { category: MemoryItem['category']; title: string; content: string; tags: string[] }
  ) =>
    request<MemoryItem>(baseUrl, '/memory', {
      method: 'POST',
      body: JSON.stringify(item),
    }),
  deleteMemory: (baseUrl: string, id: number) =>
    request<{ deleted: boolean }>(baseUrl, `/memory/${id}`, { method: 'DELETE' }),

  listDevices: (baseUrl: string) => request<DeviceItem[]>(baseUrl, '/devices'),
  registerDevice: (baseUrl: string, name: string) =>
    request<DeviceItem>(baseUrl, '/devices/register', {
      method: 'POST',
      body: JSON.stringify({ name, platform: 'android' }),
    }),

  listAgents: (baseUrl: string) =>
    request<{ count: number; agents: AgentDescriptor[] }>(baseUrl, '/agents', {}, false),
  runAgent: (baseUrl: string, name: string, message: string) =>
    request<AgentRunResult>(baseUrl, `/agents/${encodeURIComponent(name)}/run`, {
      method: 'POST',
      body: JSON.stringify({ message }),
    }),

  analyzeImage: async (
    baseUrl: string,
    uri: string,
    mimeType: string,
    fileName: string,
    prompt: string,
    language: LanguagePref = 'auto',
    useCloud = true
  ): Promise<{ kind: string; engine: string; detected_language: string; analysis: string }> => {
    const tokens = memoryTokens ?? (await loadStoredTokens());
    const form = new FormData();
    form.append('file', { uri, name: fileName, type: mimeType } as unknown as Blob);
    form.append('prompt', prompt || 'Describe this image clearly.');
    form.append('language', language);
    form.append('use_cloud', String(useCloud));

    const res = await fetch(`${normalizeApiPrefix(baseUrl)}/vision/analyze`, {
      method: 'POST',
      headers: tokens?.access_token ? { Authorization: `Bearer ${tokens.access_token}` } : undefined,
      body: form,
    });
    if (!res.ok) {
      const data = (await res.json().catch(() => ({}))) as { detail?: unknown };
      throw new Error(typeof data.detail === 'string' ? data.detail : `HTTP ${res.status}`);
    }
    return res.json();
  },
};
