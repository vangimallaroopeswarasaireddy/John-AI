export type AIProviderId = 'gemini' | 'openai' | 'openrouter' | 'local_status';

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
}

export interface ChatMessage {
  id: number;
  conversation_id: number;
  role: 'user' | 'assistant' | 'system';
  content: string;
  provider?: string | null;
  model?: string | null;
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
  python_version: string;
  hostname: string;
  cpu_count: number;
  uptime_seconds: number;
  backend_status: 'online' | 'degraded';
  active_provider: string;
  timestamp: string;
}

export interface AuditLogEntry {
  id: number;
  event_type: string;
  resource: string;
  action: string;
  status: 'allowed' | 'denied' | 'success' | 'error';
  details: string;
  created_at: string;
}
