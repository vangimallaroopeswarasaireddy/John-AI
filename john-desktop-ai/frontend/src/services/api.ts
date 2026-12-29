const API_BASE = 'http://127.0.0.1:8100/api/v1';

async function req<T>(path: string, options: RequestInit = {}): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    headers: options.body ? { 'Content-Type': 'application/json' } : undefined,
    ...options,
  });
  if (!res.ok) {
    let detail = `HTTP ${res.status}`;
    try {
      const data = await res.json();
      if (data?.detail) detail = String(data.detail);
    } catch {
      // ignore parse failure
    }
    throw new Error(detail);
  }
  return (await res.json()) as T;
}

export interface HealthData {
  status: string;
  app_name: string;
  version: string;
  read_only_mode: boolean;
  ollama_reachable: boolean;
  configured_vision_model: string;
  configured_reasoning_model: string;
  context_length: number;
}

export interface ModelsData {
  ollama_reachable: boolean;
  ollama_version: string | null;
  installed_models: string[];
  active_vision_model: string;
  active_reasoning_model: string;
  active_loaded_model: string | null;
  context_length: number;
  last_switch_note: string | null;
  error: string | null;
}

export interface SystemData {
  read_only_mode: boolean;
  system: {
    os: string;
    cpu_count: number;
    cpu_percent?: number;
    ram_percent?: number;
    ram_total_gb?: number;
    gpu?: {
      available: boolean;
      name?: string;
      vram_total_mb?: number;
      vram_free_mb?: number;
      gpu_utilization_percent?: number;
      note?: string;
    };
  };
}

export interface TaskData {
  task_id: string;
  instruction: string;
  status: string;
  plan_hash: string;
  policy_allowed: boolean;
  policy_reason: string;
  error: string | null;
}

export interface SecurityStatusData {
  read_only_mode: boolean;
  emergency_stop_active: boolean;
  max_actions_per_task: number;
  allowed_action_types: string[];
  recent_audit_events: Array<{
    timestamp: string;
    event_type: string;
    action: string;
    status: string;
    details: string;
  }>;
}

export const desktopApi = {
  health: () => req<HealthData>('/health'),
  system: () => req<SystemData>('/system'),
  models: () => req<ModelsData>('/models'),
  unloadModel: () => req<{ unloaded: boolean; model: string | null }>('/models/unload', { method: 'POST' }),
  chat: (message: string) =>
    req<{ model: string; response: string }>('/chat', {
      method: 'POST',
      body: JSON.stringify({ message }),
    }),
  screen: () =>
    req<{ width: number; height: number; format: string; image_base64: string }>('/screen'),
  tasks: () => req<{ tasks: TaskData[] }>('/tasks'),
  cancelTask: (id: string) => req<TaskData>(`/tasks/${id}/cancel`, { method: 'POST' }),
  securityStatus: () => req<SecurityStatusData>('/security/status'),
  setEmergencyStop: (active: boolean) =>
    req<{ emergency_stop_active: boolean }>('/actions/stop', {
      method: 'POST',
      body: JSON.stringify({ active }),
    }),
};
