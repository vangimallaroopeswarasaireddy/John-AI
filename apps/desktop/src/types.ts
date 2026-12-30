export type AIProviderId = 'gemini' | 'openai' | 'openrouter' | 'local_status';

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

export interface AIModeSpec {
  id: AIModeId;
  label: string;
  description: string;
  temperature: number;
  prefer_offline: boolean;
}

export interface LanguageOption {
  code: LanguagePref;
  label: string;
}

export interface LanguageSettings {
  preferred_language: LanguagePref;
  default_mode: AIModeId;
  supported: LanguageOption[];
}

export type AssistantState = 'idle' | 'listening' | 'thinking' | 'speaking' | 'error';

export type ActiveTab =
  | 'hud'
  | 'voice'
  | 'agent-chat'
  | 'intelligence'
  | 'pc'
  | 'agents'
  | 'tasks'
  | 'memory'
  | 'security'
  | 'settings';

export interface AgentDescriptor {
  name: string;
  role: string;
  description: string;
  allowed_permissions: string[];
  requires_approval_for_actions: boolean;
  timeout_seconds: number;
}

export interface AgentRunRecord {
  run_id: string;
  agent_name: string;
  status: string;
  summary: string;
  delegation_chain: string;
  duration_ms: number;
  error: string;
  created_at: string;
}

export interface AgentRunResult {
  run_id: string;
  agent_name: string;
  status: string;
  summary: string;
  data: Record<string, unknown>;
  error: string;
}

export interface TaskItem {
  id: number;
  title: string;
  priority: 'low' | 'medium' | 'high';
  completed: boolean;
  due_date: string | null;
  created_at: string;
}

export interface ToolsResponse {
  emergency_stop_active: boolean;
  tools: ToolInfo[];
}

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

export interface ProviderInfo {
  id: AIProviderId;
  name: string;
  configured: boolean;
  default_model: string;
  models: string[];
  description: string;
  enabled?: boolean;
  env_var_name?: string;
  key_source?: 'env' | '.env' | 'missing' | 'builtin';
  env_overrides_dotenv?: boolean;
  key_format_valid?: boolean;
  format_issue?: string;
  endpoint?: string;
  auth_header?: string;
}

export interface ProviderTestResult {
  provider: string;
  model: string;
  ok: boolean;
  status: 'ok' | 'unconfigured' | 'invalid_key' | 'disabled' | 'error';
  latency_ms: number;
  message: string;
}

export interface ChatMessage {
  id: number;
  conversation_id: number;
  role: 'user' | 'assistant' | 'system';
  content: string;
  provider?: string | null;
  model?: string | null;
  mode?: string | null;
  detected_language?: string | null;
  created_at: string;
}

export interface ConversationSummary {
  id: number;
  title: string;
  provider: string;
  model: string;
  created_at: string;
  updated_at: string;
  message_count: number;
}

export interface ConversationDetail extends ConversationSummary {
  messages: ChatMessage[];
}

export interface MemoryItem {
  id: number;
  category: 'preference' | 'project' | 'personal' | 'fact';
  title: string;
  content: string;
  tags: string[];
  created_at: string;
  updated_at: string;
}

export interface ToolInfo {
  name: string;
  description: string;
  risk_level: 'read_only' | 'safe_action' | 'requires_confirmation' | 'restricted';
  requires_confirmation: boolean;
  enabled: boolean;
}

export interface SystemStatus {
  platform: string;
  hostname: string;
  python_version: string;
  cpu_count: number;
  uptime_seconds: number;
  backend_status: string;
  active_provider: string;
  cpu_percent?: number;
  ram_percent?: number;
  ram_total_gb?: number;
  ram_available_gb?: number;
  battery_percent?: number;
  power_plugged?: boolean;
  note?: string;
  windows_agent?: {
    status: 'online' | 'standalone';
    url: string;
    token_configured: boolean;
    version?: string;
  };
}

export interface AuditLogEntry {
  id: number;
  event_type: string;
  resource: string;
  action: string;
  status: string;
  details: string;
  created_at: string;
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
  timestamp: string;
}

export interface AgentChatChannel {
  id: number;
  slug: string;
  name: string;
  description: string;
  kind: 'channel' | 'dm';
  dm_agent_name: string | null;
  members: string[];
  message_count: number;
  created_at: string;
}

export interface AgentChatProfile {
  agent_name: string;
  display_name: string;
  role_title: string;
  instructions: string;
  preferred_provider: string;
  preferred_model: string;
  monthly_budget_usd: number;
  spent_usd: number;
  budget_exceeded: boolean;
  enabled: boolean;
}

export interface AgentChatApproval {
  id: number;
  channel_id: number;
  agent_name: string;
  action_title: string;
  action_details: string;
  tool_name: string | null;
  status: 'pending' | 'approved' | 'declined';
  decision_note: string;
  execution_result: string;
  created_at: string;
  decided_at: string | null;
}

export interface AgentChatMessage {
  id: number;
  channel_id: number;
  parent_message_id: number | null;
  author_type: 'user' | 'agent' | 'system';
  author_name: string;
  content: string;
  routed_by: string;
  provider: string;
  model: string;
  estimated_cost_usd: number;
  approval: AgentChatApproval | null;
  trace: Array<Record<string, unknown>>;
  thread_reply_count: number;
  created_at: string;
}

export interface AgentChatBootstrap {
  channels: AgentChatChannel[];
  dms: AgentChatChannel[];
  agents: AgentChatProfile[];
  pending_approvals_count: number;
}

export interface AgentChatSendResponse {
  router: {
    routed_by: string;
    selected_agents: string[];
    rationale: string;
  };
  user_message: AgentChatMessage;
  agent_messages: AgentChatMessage[];
  approvals_created: AgentChatApproval[];
}

export interface AgentChatInbox {
  pending_approvals: AgentChatApproval[];
  security_alerts: AgentChatMessage[];
}

export interface KgEntity {
  id: number;
  name: string;
  entity_type: 'person' | 'project' | 'tool' | 'preference' | 'goal' | 'concept' | 'decision';
  summary: string;
  source: string;
  created_at: string;
  updated_at: string;
}

export interface KgRelation {
  id: number;
  source_id: number;
  source_name: string;
  relation: string;
  target_id: number;
  target_name: string;
  note: string;
  created_at: string;
}

export interface KgGraph {
  entity_count: number;
  relation_count: number;
  entities: KgEntity[];
  relations: KgRelation[];
}

export interface AutonomousStep {
  index: number;
  phase: string;
  title: string;
  kind: string;
  target: string;
  status: string;
  attempts: number;
  verified: boolean;
  summary: string;
  duration_ms: number;
}

export interface AutonomousRunResult {
  run_id: string;
  goal: string;
  status: string;
  step_count: number;
  verified_steps: number;
  duration_ms: number;
  summary: string;
  steps: AutonomousStep[];
  created_at?: string;
}

export interface AgentRoutine {
  id: number;
  name: string;
  channel_slug: string;
  agent_name: string;
  prompt: string;
  cadence: 'daily' | 'weekly' | 'interval_hours';
  interval_hours: number;
  enabled: boolean;
  use_llm: boolean;
  last_run_at: string | null;
  last_status: string;
  last_summary: string;
  created_at: string;
}
