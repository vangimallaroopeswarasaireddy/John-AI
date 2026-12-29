const API_BASE = 'http://127.0.0.1:8200/api/v1';

export type LanguageCode = 'en' | 'te' | 'te-en' | 'te-roman';

export async function brainRequest<T>(path: string, opts: RequestInit = {}): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    headers: opts.body ? { 'Content-Type': 'application/json' } : undefined,
    ...opts,
  });
  if (!res.ok) {
    const body = await res.json().catch(() => ({}));
    throw new Error(typeof body.detail === 'string' ? body.detail : `HTTP ${res.status}`);
  }
  return (await res.json()) as T;
}

export interface CloudProviderStatus {
  id: string;
  configured: boolean;
  default_model: string;
  active_enabled: boolean;
}

export interface BrainStatus {
  version: string;
  status: string;
  read_only_mode: boolean;
  cloud_enabled: boolean;
  internet_updates_enabled: boolean;
  emergency_stop_active: boolean;
  preferred_language: LanguageCode;
  registered_agents: number;
  cloud_providers?: CloudProviderStatus[];
  knowledge: { documents: number; chunks: number; embeddings: number };
  approved_memories: number;
  learning: {
    total_feedback: number;
    average_rating: number | null;
    positive_rate: number | null;
    open_knowledge_gaps: number;
    weight_training_active: boolean;
    note: string;
  };
  updates: {
    internet_updates_enabled: boolean;
    paused: boolean;
    allowed_domains: string[];
    total_documents: number;
    stale_documents: number;
    last_update_at: string | null;
    scheduled_sources?: string[];
  };
  training: {
    datasets: number;
    model_versions: number;
    deployed_model: string | null;
    live_weight_training_active: boolean;
  };
}

export interface AgentInfo {
  name: string;
  role: string;
  description: string;
  requires_approval_for_actions: boolean;
}

export interface AgentRun {
  id: string;
  agent_name: string;
  task_summary: string;
  status: string;
  latency_ms: number;
  result_summary: string;
  error: string | null;
  created_at: string;
}

export interface OrchestrateResult {
  status: string;
  intent: string;
  language: { language: LanguageCode; label: string; roman_telugu_markers?: string[] };
  agent_trace: Array<{ agent: string; run_id: string; status: string; summary: string }>;
  citations: Array<{ title: string; path: string; source_url?: string | null; score: number; snippet: string }>;
  model_used: string | null;
  model_error?: string | null;
  response: string | null;
}

export interface KnowledgeDoc {
  id: string;
  title: string;
  path: string;
  source_url: string | null;
  verified_source: boolean;
  is_stale: boolean;
  chunk_count: number;
  created_at: string;
}

export interface UpdateHistoryItem {
  id: string;
  url: string;
  domain: string;
  status: string;
  chunk_count: number;
  summary: string;
  error: string | null;
  created_at: string;
}

export interface UpdateSummary {
  window: 'daily' | 'weekly';
  total_updates: number;
  indexed_count: number;
  error_count: number;
  chunks_added: number;
}

export interface TrainingDataset {
  id: string;
  name: string;
  languages: string;
  description: string;
  sample_count: number;
  status: string;
}

export interface ModelVersion {
  id: string;
  version_tag: string;
  base_model: string;
  eval_score: number | null;
  status: string;
  created_at: string;
}

export interface KnowledgeGap {
  id: string;
  query_or_topic: string;
  source: string;
  status: string;
  details: string;
  created_at: string;
}

export const brainApi = {
  status: () => brainRequest<BrainStatus>('/brain/status'),
  orchestrate: (message: string, privacy_level: 'local_only' | 'cloud_allowed' = 'local_only') =>
    brainRequest<OrchestrateResult>('/brain/orchestrate', {
      method: 'POST',
      body: JSON.stringify({ message, privacy_level, invoke_model: true }),
    }),
  agents: () => brainRequest<{ count: number; agents: AgentInfo[] }>('/agents'),
  agentRuns: () => brainRequest<{ runs: AgentRun[] }>('/agents/runs?limit=30'),
  runAgent: (name: string, message: string) =>
    brainRequest<{ run_id: string; status: string; summary: string }>(`/agents/${name}/run`, {
      method: 'POST',
      body: JSON.stringify({ message }),
    }),
  setLanguagePref: (preferred_language: LanguageCode) =>
    brainRequest<{ preferred_language: LanguageCode }>('/language/preference', {
      method: 'PUT',
      body: JSON.stringify({ preferred_language }),
    }),
  detectLanguage: (text: string) =>
    brainRequest<{ language: LanguageCode; label: string; roman_telugu_markers: string[] }>('/language/detect', {
      method: 'POST',
      body: JSON.stringify({ text }),
    }),
  terms: () =>
    brainRequest<{ terms: Array<{ id: string; term: string; translation: string; source_lang: string; target_lang: string }> }>(
      '/language/terms'
    ),
  learnTerm: (term: string, translation: string, source_lang: LanguageCode, target_lang: LanguageCode) =>
    brainRequest('/language/learn', {
      method: 'POST',
      body: JSON.stringify({ term, translation, source_lang, target_lang }),
    }),
  corrections: () =>
    brainRequest<{ corrections: Array<{ id: string; language: string; original_text: string; corrected_text: string }> }>(
      '/language/corrections'
    ),
  addCorrection: (language: LanguageCode, original_text: string, corrected_text: string) =>
    brainRequest('/language/corrections', {
      method: 'POST',
      body: JSON.stringify({ language, original_text, corrected_text, approved: true }),
    }),
  documents: () => brainRequest<{ documents: KnowledgeDoc[] }>('/knowledge/documents'),
  deleteDocument: (id: string) => brainRequest(`/knowledge/documents/${id}`, { method: 'DELETE' }),
  updatesHistory: () => brainRequest<{ updates: UpdateHistoryItem[] }>('/updates/history'),
  updatesSummary: (window: 'daily' | 'weekly') => brainRequest<UpdateSummary>(`/updates/summary?window=${window}`),
  pauseUpdates: () => brainRequest('/updates/pause', { method: 'POST' }),
  resumeUpdates: () => brainRequest('/updates/resume', { method: 'POST' }),
  refreshUrl: (url: string) =>
    brainRequest('/updates/refresh', {
      method: 'POST',
      body: JSON.stringify({ url }),
    }),
  setScheduledSources: (urls: string[]) =>
    brainRequest<{ scheduled_sources: string[] }>('/updates/sources', {
      method: 'PUT',
      body: JSON.stringify({ urls }),
    }),
  gaps: () => brainRequest<{ gaps: KnowledgeGap[] }>('/learning/gaps?status=open'),
  resolveGap: (id: string) => brainRequest(`/learning/gaps/${id}/resolve`, { method: 'POST' }),
  datasets: () => brainRequest<{ datasets: TrainingDataset[] }>('/training/datasets'),
  createDataset: (name: string, languages: string) =>
    brainRequest('/training/datasets', {
      method: 'POST',
      body: JSON.stringify({ name, languages, consented: true }),
    }),
  models: () => brainRequest<{ models: ModelVersion[] }>('/training/models'),
  approveModel: (id: string) => brainRequest(`/training/models/${id}/approve`, { method: 'POST' }),
  deployModel: (id: string) => brainRequest(`/training/models/${id}/deploy`, { method: 'POST' }),
  rollbackModel: (id: string) => brainRequest(`/training/models/${id}/rollback`, { method: 'POST' }),
  qloraConfig: () => brainRequest<Record<string, unknown>>('/training/qlora-config'),
  approvals: () => brainRequest<{ approvals: Array<{ id: string; task_id: string; plan_hash: string }> }>('/approvals'),
  approve: (id: string) => brainRequest(`/approvals/${id}/approve`, { method: 'POST' }),
  reject: (id: string) => brainRequest(`/approvals/${id}/reject`, { method: 'POST' }),
  audit: () =>
    brainRequest<{ events: Array<{ id: string; event_type: string; action: string; status: string; details: string }> }>(
      '/audit?limit=30'
    ),
  setStop: (active: boolean) =>
    brainRequest('/actions/stop', { method: 'POST', body: JSON.stringify({ active }) }),
};
