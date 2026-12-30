import * as Google from 'expo-auth-session/providers/google';
import * as ImagePicker from 'expo-image-picker';
import * as Speech from 'expo-speech';
import { StatusBar } from 'expo-status-bar';
import * as WebBrowser from 'expo-web-browser';
import React, { useCallback, useEffect, useState } from 'react';
import {
  SafeAreaView,
  ScrollView,
  StyleSheet,
  Text,
  TextInput,
  TouchableOpacity,
  View,
} from 'react-native';
import {
  DEFAULT_ANDROID_API_URL,
  loadStoredTokens,
  mobileApi,
  type AgentChatChannel,
  type AgentChatMessage,
  type AgentDescriptor,
  type AgentRoutine,
  type AgentRunResult,
  type AIModeId,
  type AutonomousRunResult,
  type DeviceItem,
  type HealthInfo,
  type LanguagePref,
  type McpCatalogEntry,
  type MemoryItem,
  type NoteItem,
  type PcGpuInfo,
  type TaskItem,
  type UserProfile,
} from './src/api';

WebBrowser.maybeCompleteAuthSession();

type Tab = 'chat' | 'team' | 'brain' | 'pc' | 'tasks' | 'more';

const AI_MODES: AIModeId[] = [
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
];

const LANGUAGES: LanguagePref[] = ['auto', 'en', 'te', 'te-en', 'te-roman'];

export default function App() {
  const [tab, setTab] = useState<Tab>('chat');
  const [baseUrl, setBaseUrl] = useState(DEFAULT_ANDROID_API_URL);
  const [health, setHealth] = useState<HealthInfo | null>(null);
  const [user, setUser] = useState<UserProfile | null>(null);
  const [androidClientId, setAndroidClientId] = useState('');

  // Command Chat
  const [mode, setMode] = useState<AIModeId>('auto');
  const [language, setLanguage] = useState<LanguagePref>('auto');
  const [message, setMessage] = useState('');
  const [convId, setConvId] = useState<number | null>(null);
  const [reply, setReply] = useState<{
    text: string;
    mode: string;
    lang: string;
    provider: string;
  } | null>(null);
  const [selectedImageUri, setSelectedImageUri] = useState<string | null>(null);

  // Agent Chat (Team)
  const [channels, setChannels] = useState<AgentChatChannel[]>([]);
  const [activeChannelId, setActiveChannelId] = useState<number | null>(null);
  const [teamMessages, setTeamMessages] = useState<AgentChatMessage[]>([]);
  const [teamInput, setTeamInput] = useState('');

  // Intelligence Hub (Brain)
  const [goalInput, setGoalInput] = useState('');
  const [solveResult, setSolveResult] = useState<AutonomousRunResult | null>(null);
  const [kgQuery, setKgQuery] = useState('');
  const [kgFacts, setKgFacts] = useState<string[]>([]);
  const [routines, setRoutines] = useState<AgentRoutine[]>([]);
  const [researchUrl, setResearchUrl] = useState('');
  const [researchSummary, setResearchSummary] = useState<string | null>(null);
  const [mcpCatalog, setMcpCatalog] = useState<McpCatalogEntry[]>([]);
  const [mcpQuery, setMcpQuery] = useState('topic:mcp-server');

  // Local PC Agent
  const [pcData, setPcData] = useState<{
    cpu: number;
    ram: number;
    disk: number;
    bat: number | null;
    mode: 'auto' | 'offline' | 'online';
    localModel: string;
    gpu?: PcGpuInfo;
    ollamaOnline: boolean;
    updateStatus: string;
    autoEnabled: boolean;
    nextRun: string | null;
  } | null>(null);

  // Tasks, Notes, Memory, Agents, Devices
  const [tasks, setTasks] = useState<TaskItem[]>([]);
  const [newTask, setNewTask] = useState('');
  const [notes, setNotes] = useState<NoteItem[]>([]);
  const [noteTitle, setNoteTitle] = useState('');
  const [noteBody, setNoteBody] = useState('');
  const [memories, setMemories] = useState<MemoryItem[]>([]);
  const [memTitle, setMemTitle] = useState('');
  const [memContent, setMemContent] = useState('');
  const [agents, setAgents] = useState<AgentDescriptor[]>([]);
  const [selectedAgent, setSelectedAgent] = useState('master');
  const [agentPrompt, setAgentPrompt] = useState('');
  const [agentResult, setAgentResult] = useState<AgentRunResult | null>(null);
  const [devices, setDevices] = useState<DeviceItem[]>([]);

  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const effectiveClientId = androidClientId.trim() || health?.google_client_id || 'unconfigured';
  const [googleReq, googleRes, promptGoogleAsync] = Google.useIdTokenAuthRequest({
    webClientId: effectiveClientId,
    androidClientId: androidClientId.trim() || undefined,
  });

  const refreshHealth = useCallback(async () => {
    setError(null);
    try {
      const [h, ag] = await Promise.all([mobileApi.health(baseUrl), mobileApi.listAgents(baseUrl)]);
      setHealth(h);
      setAgents(ag.agents);
      const tokens = await loadStoredTokens();
      if (tokens) {
        const me = await mobileApi.me(baseUrl);
        setUser(me);
      }
    } catch (e) {
      setHealth(null);
      setError(e instanceof Error ? e.message : 'Unable to reach JOHN AI backend (:8000).');
    }
  }, [baseUrl]);

  const refreshUserData = useCallback(async () => {
    if (!user) return;
    try {
      const [t, n, m, d, boot, rt, cat] = await Promise.all([
        mobileApi.listTasks(baseUrl),
        mobileApi.listNotes(baseUrl),
        mobileApi.listMemories(baseUrl),
        mobileApi.listDevices(baseUrl),
        mobileApi.agentChatBootstrap(baseUrl),
        mobileApi.listRoutines(baseUrl),
        mobileApi.mcpCatalog(baseUrl),
      ]);
      setTasks(t);
      setNotes(n);
      setMemories(m);
      setDevices(d);
      setChannels(boot.channels);
      if (boot.channels.length > 0) {
        setActiveChannelId((prev) => prev ?? boot.channels[0].id);
      }
      setRoutines(rt.routines);
      setMcpCatalog(cat.entries);
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Failed to sync user data.');
    }
  }, [baseUrl, user]);

  const refreshPc = useCallback(async () => {
    if (!user) return;
    try {
      const [st, g, sch] = await Promise.all([
        mobileApi.pcStatus(baseUrl),
        mobileApi.pcGpu(baseUrl),
        mobileApi.pcUpdateSchedule(baseUrl),
      ]);
      setPcData({
        cpu: st.system.cpu_percent,
        ram: st.system.ram_percent,
        disk: st.system.disk_c_free_gb,
        bat: st.system.battery_percent,
        mode: st.router.mode,
        localModel: st.router.local_model,
        gpu: g.gpu,
        ollamaOnline: g.ollama_online,
        updateStatus: st.update_status.running ? 'running' : String(st.update_status.status || 'ok'),
        autoEnabled: sch.enabled,
        nextRun: sch.next_run,
      });
    } catch (e) {
      setError(e instanceof Error ? e.message : 'PC Bridge (:8787) offline.');
    }
  }, [baseUrl, user]);

  useEffect(() => {
    refreshHealth();
  }, [refreshHealth]);

  useEffect(() => {
    if (user) refreshUserData();
  }, [user, refreshUserData]);

  useEffect(() => {
    if (user && activeChannelId !== null && tab === 'team') {
      mobileApi
        .agentChatMessages(baseUrl, activeChannelId)
        .then((res) => setTeamMessages(res.messages))
        .catch((e) => setError(e instanceof Error ? e.message : 'Failed to load channel.'));
    }
  }, [user, activeChannelId, tab, baseUrl]);

  useEffect(() => {
    if (user && tab === 'pc') refreshPc();
  }, [user, tab, refreshPc]);

  useEffect(() => {
    if (googleRes?.type === 'success') {
      const idToken = googleRes.params?.id_token;
      if (!idToken) {
        setError('Google did not return an ID token.');
        return;
      }
      mobileApi
        .googleLogin(baseUrl, idToken)
        .then((res) => {
          setUser(res.user);
          setNotice('Signed in with Google.');
        })
        .catch((e) => setError(e instanceof Error ? e.message : 'Google login failed.'));
    }
  }, [googleRes, baseUrl]);

  const handleSend = async () => {
    if (!message.trim()) return;
    setError(null);
    setNotice(null);
    try {
      const res = await mobileApi.chat(baseUrl, {
        message: message.trim(),
        conversation_id: convId,
        mode,
        language,
        provider: mode === 'offline' ? 'local_status' : undefined,
      });
      setConvId(res.conversation_id);
      setReply({
        text: res.assistant_message.content,
        mode: res.mode,
        lang: res.detected_language,
        provider: res.provider,
      });
      setMessage('');
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Chat failed.');
    }
  };

  const handleTeamSend = async () => {
    if (!teamInput.trim() || !activeChannelId) return;
    setError(null);
    try {
      const res = await mobileApi.agentChatSend(baseUrl, activeChannelId, teamInput.trim(), true);
      setTeamMessages((prev) => [...prev, res.user_message, ...res.agent_messages]);
      setTeamInput('');
      setNotice(`Routed (${res.router.routed_by}): ${res.router.selected_agents.join(', ')}`);
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Agent Chat send failed.');
    }
  };

  const handlePickImage = async () => {
    setError(null);
    const perm = await ImagePicker.requestMediaLibraryPermissionsAsync();
    if (!perm.granted) {
      setError('Media permission is required to select an image.');
      return;
    }
    const picked = await ImagePicker.launchImageLibraryAsync({
      mediaTypes: ['images'],
      quality: 0.7,
    });
    if (!picked.canceled && picked.assets[0]) {
      const asset = picked.assets[0];
      setSelectedImageUri(asset.uri);
      setNotice('Analyzing image...');
      try {
        const res = await mobileApi.analyzeImage(
          baseUrl,
          asset.uri,
          asset.mimeType || 'image/jpeg',
          asset.fileName || 'photo.jpg',
          message.trim() || 'Describe this image clearly.',
          language,
          mode !== 'offline'
        );
        setReply({
          text: res.analysis,
          mode: 'vision',
          lang: res.detected_language,
          provider: res.engine,
        });
        setNotice(`Analyzed with ${res.engine}.`);
      } catch (e) {
        setError(e instanceof Error ? e.message : 'Image analysis failed.');
      }
    }
  };

  const handleSpeak = () => {
    if (!reply?.text) return;
    Speech.stop();
    Speech.speak(reply.text, { language: reply.lang.startsWith('te') ? 'te-IN' : 'en-US' });
  };

  const handleLogout = async () => {
    Speech.stop();
    await mobileApi.logout(baseUrl);
    setUser(null);
    setConvId(null);
    setReply(null);
    setPcData(null);
  };

  return (
    <SafeAreaView style={styles.root}>
      <StatusBar style="light" />
      <View style={styles.header}>
        <View style={styles.brandRow}>
          <View style={styles.logoBadge}>
            <Text style={styles.logoLetter}>J</Text>
          </View>
          <View>
            <Text style={styles.brand}>JOHN AI</Text>
            <Text style={styles.subBrand}>v0.3.0 · Android</Text>
          </View>
        </View>
        <Text style={[styles.badge, !health && { color: '#fb7185' }]}>
          {health ? `Online · ${health.password_hash_backend}` : 'Offline'}
        </Text>
      </View>

      {error ? <Text style={styles.error}>{error}</Text> : null}
      {notice ? <Text style={styles.notice}>{notice}</Text> : null}

      {!user ? (
        <ScrollView contentContainerStyle={styles.content}>
          <View style={styles.card}>
            <Text style={styles.heading}>Sign in to JOHN AI</Text>
            <Text style={styles.meta}>
              Emulator: http://10.0.2.2:8000 · Physical phone: your Windows PC LAN IP.
            </Text>
            <TextInput
              style={styles.input}
              value={baseUrl}
              onChangeText={setBaseUrl}
              autoCapitalize="none"
              placeholder="http://10.0.2.2:8000"
              placeholderTextColor="#64748b"
            />
            <TextInput
              style={styles.input}
              value={androidClientId}
              onChangeText={setAndroidClientId}
              autoCapitalize="none"
              placeholder="Optional Android OAuth Client ID"
              placeholderTextColor="#64748b"
            />
            <TouchableOpacity style={styles.btnOutline} onPress={refreshHealth}>
              <Text style={styles.pillText}>Refresh Status</Text>
            </TouchableOpacity>
            <TouchableOpacity
              style={[
                styles.btn,
                (!health?.google_auth_configured && !androidClientId.trim()) || !googleReq
                  ? styles.btnDisabled
                  : null,
              ]}
              disabled={(!health?.google_auth_configured && !androidClientId.trim()) || !googleReq}
              onPress={() => promptGoogleAsync()}
            >
              <Text style={styles.btnText}>Continue with Google</Text>
            </TouchableOpacity>
            <Text style={styles.meta}>
              OAuth 2.0 RS256 · Encrypted SecureStore · Push-to-talk only
            </Text>
          </View>
        </ScrollView>
      ) : (
        <>
          <ScrollView contentContainerStyle={styles.content}>
            {tab === 'chat' && (
              <View style={styles.card}>
                <Text style={styles.heading}>Command Chat</Text>
                <ScrollView horizontal showsHorizontalScrollIndicator={false}>
                  <View style={styles.row}>
                    {AI_MODES.map((m) => (
                      <TouchableOpacity
                        key={m}
                        style={[styles.pill, mode === m && styles.pillActive]}
                        onPress={() => setMode(m)}
                      >
                        <Text style={styles.pillText}>{m}</Text>
                      </TouchableOpacity>
                    ))}
                  </View>
                </ScrollView>
                <View style={styles.row}>
                  {LANGUAGES.map((l) => (
                    <TouchableOpacity
                      key={l}
                      style={[styles.pill, language === l && styles.pillActive]}
                      onPress={() => {
                        setLanguage(l);
                        mobileApi.setLanguage(baseUrl, l).catch(() => {});
                      }}
                    >
                      <Text style={styles.pillText}>{l}</Text>
                    </TouchableOpacity>
                  ))}
                </View>
                <TextInput
                  style={styles.input}
                  placeholder="Ask in English, Telugu, or check PC CPU/battery..."
                  placeholderTextColor="#64748b"
                  value={message}
                  onChangeText={setMessage}
                  multiline
                />
                <View style={styles.row}>
                  <TouchableOpacity style={[styles.btn, { flex: 1 }]} onPress={handleSend}>
                    <Text style={styles.btnText}>Send</Text>
                  </TouchableOpacity>
                  <TouchableOpacity style={styles.btnOutline} onPress={handlePickImage}>
                    <Text style={styles.pillText}>{selectedImageUri ? 'Image ✓' : 'Image'}</Text>
                  </TouchableOpacity>
                </View>
                {reply && (
                  <View style={styles.replyBox}>
                    <Text style={styles.meta}>
                      {reply.mode} · {reply.lang} · {reply.provider}
                    </Text>
                    <Text style={styles.bodyText}>{reply.text}</Text>
                    <TouchableOpacity style={styles.btnOutline} onPress={handleSpeak}>
                      <Text style={styles.pillText}>Read Aloud</Text>
                    </TouchableOpacity>
                  </View>
                )}
              </View>
            )}

            {tab === 'team' && (
              <View style={styles.card}>
                <Text style={styles.heading}>Agent Chat Workspace</Text>
                <ScrollView horizontal showsHorizontalScrollIndicator={false}>
                  <View style={styles.row}>
                    {channels.map((ch) => (
                      <TouchableOpacity
                        key={ch.id}
                        style={[styles.pill, activeChannelId === ch.id && styles.pillActive]}
                        onPress={() => setActiveChannelId(ch.id)}
                      >
                        <Text style={styles.pillText}>#{ch.name}</Text>
                      </TouchableOpacity>
                    ))}
                  </View>
                </ScrollView>
                {teamMessages.slice(-12).map((m) => (
                  <View key={m.id} style={styles.listItem}>
                    <Text style={styles.meta}>
                      {m.author_type === 'user' ? m.author_name : `@${m.author_name}`}
                      {m.routed_by ? ` · ${m.routed_by}` : ''}
                    </Text>
                    <Text style={styles.bodyText}>{m.content}</Text>
                    {m.approval && m.approval.status === 'pending' && (
                      <View style={styles.row}>
                        <TouchableOpacity
                          style={[styles.btn, { backgroundColor: '#10b981', flex: 1 }]}
                          onPress={() =>
                            mobileApi
                              .agentChatDecideApproval(baseUrl, m.approval!.id, true)
                              .then(() => {
                                if (activeChannelId !== null) {
                                  return mobileApi
                                    .agentChatMessages(baseUrl, activeChannelId)
                                    .then((r) => setTeamMessages(r.messages));
                                }
                              })
                          }
                        >
                          <Text style={styles.btnText}>Approve</Text>
                        </TouchableOpacity>
                        <TouchableOpacity
                          style={[styles.btn, { backgroundColor: '#f43f5e', flex: 1 }]}
                          onPress={() =>
                            mobileApi
                              .agentChatDecideApproval(baseUrl, m.approval!.id, false)
                              .then(() => {
                                if (activeChannelId !== null) {
                                  return mobileApi
                                    .agentChatMessages(baseUrl, activeChannelId)
                                    .then((r) => setTeamMessages(r.messages));
                                }
                              })
                          }
                        >
                          <Text style={styles.btnText}>Decline</Text>
                        </TouchableOpacity>
                      </View>
                    )}
                  </View>
                ))}
                <TextInput
                  style={styles.input}
                  placeholder="@coding @research or message the team..."
                  placeholderTextColor="#64748b"
                  value={teamInput}
                  onChangeText={setTeamInput}
                />
                <TouchableOpacity style={styles.btn} onPress={handleTeamSend}>
                  <Text style={styles.btnText}>Post to Channel</Text>
                </TouchableOpacity>
              </View>
            )}

            {tab === 'brain' && (
              <View style={styles.card}>
                <Text style={styles.heading}>Plan → Verify Task Loop</Text>
                <TextInput
                  style={styles.input}
                  placeholder="Goal (e.g. Check GPU and plan review)"
                  placeholderTextColor="#64748b"
                  value={goalInput}
                  onChangeText={setGoalInput}
                />
                <TouchableOpacity
                  style={styles.btn}
                  onPress={() =>
                    goalInput.trim() &&
                    mobileApi
                      .solveGoal(baseUrl, goalInput.trim())
                      .then(setSolveResult)
                      .catch((e) => setError(e instanceof Error ? e.message : 'Solve failed'))
                  }
                >
                  <Text style={styles.btnText}>Solve Goal</Text>
                </TouchableOpacity>
                {solveResult && (
                  <View style={styles.replyBox}>
                    <Text style={styles.meta}>
                      {solveResult.status} · {solveResult.verified_steps}/{solveResult.step_count} verified · {solveResult.duration_ms}ms
                    </Text>
                    <Text style={styles.bodyText}>{solveResult.summary}</Text>
                  </View>
                )}

                <Text style={styles.heading}>Knowledge Graph Recall</Text>
                <TextInput
                  style={styles.input}
                  placeholder="Search connected facts..."
                  placeholderTextColor="#64748b"
                  value={kgQuery}
                  onChangeText={setKgQuery}
                />
                <TouchableOpacity
                  style={styles.btnOutline}
                  onPress={() =>
                    mobileApi
                      .kgRecall(baseUrl, kgQuery.trim())
                      .then((r) => setKgFacts(r.facts))
                      .catch((e) => setError(e instanceof Error ? e.message : 'KG failed'))
                  }
                >
                  <Text style={styles.pillText}>Recall Facts</Text>
                </TouchableOpacity>
                {kgFacts.map((f, i) => (
                  <Text key={i} style={styles.meta}>• {f}</Text>
                ))}

                <Text style={styles.heading}>Web Research Reader</Text>
                <TextInput
                  style={styles.input}
                  placeholder="https://docs.python.org/3/"
                  placeholderTextColor="#64748b"
                  autoCapitalize="none"
                  value={researchUrl}
                  onChangeText={setResearchUrl}
                />
                <TouchableOpacity
                  style={styles.btnOutline}
                  onPress={() =>
                    researchUrl.trim() &&
                    mobileApi
                      .researchFetch(baseUrl, researchUrl.trim(), true)
                      .then((r) => setResearchSummary(`${r.title}\n\n${r.markdown.slice(0, 500)}`))
                      .catch((e) => setError(e instanceof Error ? e.message : 'Fetch failed'))
                  }
                >
                  <Text style={styles.pillText}>Read &amp; Save to KG</Text>
                </TouchableOpacity>
                {researchSummary && <Text style={styles.bodyText}>{researchSummary}</Text>}

                <Text style={styles.heading}>GitHub MCP Auto-Learn ({mcpCatalog.length})</Text>
                <TextInput
                  style={styles.input}
                  placeholder="topic:mcp-server"
                  placeholderTextColor="#64748b"
                  autoCapitalize="none"
                  value={mcpQuery}
                  onChangeText={setMcpQuery}
                />
                <TouchableOpacity
                  style={styles.btn}
                  onPress={() =>
                    mobileApi
                      .mcpDiscoverGithub(baseUrl, mcpQuery.trim() || 'topic:mcp-server')
                      .then((r) => {
                        setNotice(`Learned ${r.learned_count} MCP repos (${r.added} new).`);
                        refreshUserData();
                      })
                      .catch((e) => setError(e instanceof Error ? e.message : 'GitHub scan failed'))
                  }
                >
                  <Text style={styles.btnText}>Find &amp; Learn MCPs</Text>
                </TouchableOpacity>

                <Text style={styles.heading}>Routines ({routines.length})</Text>
                {routines.map((r) => (
                  <View key={r.id} style={styles.listItem}>
                    <Text style={styles.bodyText}>{r.name}</Text>
                    <Text style={styles.meta}>
                      #{r.channel_slug} · @{r.agent_name} · {r.last_status}
                    </Text>
                    <TouchableOpacity
                      style={styles.btnOutline}
                      onPress={() =>
                        mobileApi
                          .runRoutineNow(baseUrl, r.id)
                          .then((res) => {
                            setNotice(`Posted to #${res.routine.channel_slug}`);
                            refreshUserData();
                          })
                          .catch((e) => setError(e instanceof Error ? e.message : 'Run failed'))
                      }
                    >
                      <Text style={styles.pillText}>Run Now</Text>
                    </TouchableOpacity>
                  </View>
                ))}
              </View>
            )}

            {tab === 'pc' && (
              <View style={styles.card}>
                <Text style={styles.heading}>Dell G15 PC Agent (:8787)</Text>
                <TouchableOpacity style={styles.btnOutline} onPress={refreshPc}>
                  <Text style={styles.pillText}>Refresh Telemetry</Text>
                </TouchableOpacity>
                {pcData && (
                  <>
                    <View style={styles.listItem}>
                      <Text style={styles.bodyText}>
                        CPU: {pcData.cpu}% · RAM: {pcData.ram}% · Disk: {pcData.disk} GB free
                      </Text>
                      <Text style={styles.meta}>
                        Battery: {pcData.bat !== null ? `${pcData.bat}%` : 'AC'} · Model: {pcData.localModel}
                      </Text>
                      <Text style={styles.bodyText}>
                        GPU: {pcData.gpu?.available
                          ? `${pcData.gpu.utilization_gpu_percent}% (${pcData.gpu.memory_used_mb}/${pcData.gpu.memory_total_mb} MiB, ${pcData.gpu.temperature_c}°C)`
                          : 'N/A'}
                      </Text>
                      <Text style={styles.meta}>
                        Ollama GPU: {pcData.ollamaOnline ? 'READY' : 'Stopped'} · Update: {pcData.updateStatus}
                      </Text>
                    </View>
                    <View style={styles.row}>
                      {(['auto', 'offline', 'online'] as const).map((m) => (
                        <TouchableOpacity
                          key={m}
                          style={[styles.pill, pcData.mode === m && styles.pillActive]}
                          onPress={() => mobileApi.pcSetMode(baseUrl, m).then(refreshPc)}
                        >
                          <Text style={styles.pillText}>{m.toUpperCase()}</Text>
                        </TouchableOpacity>
                      ))}
                    </View>
                    <TouchableOpacity
                      style={styles.btn}
                      onPress={() =>
                        mobileApi
                          .pcStartOllama(baseUrl)
                          .then(() => {
                            setNotice('Ollama CUDA GPU ready.');
                            refreshPc();
                          })
                          .catch((e) => setError(e instanceof Error ? e.message : 'Start GPU failed'))
                      }
                    >
                      <Text style={styles.btnText}>{pcData.ollamaOnline ? 'GPU READY' : 'START GPU'}</Text>
                    </TouchableOpacity>
                    <View style={styles.row}>
                      <TouchableOpacity
                        style={[styles.btnOutline, { flex: 1 }]}
                        onPress={() =>
                          mobileApi
                            .pcRunUpdate(baseUrl, true)
                            .then(() => {
                              setNotice('Update started on PC.');
                              refreshPc();
                            })
                            .catch((e) => setError(e instanceof Error ? e.message : 'Update failed'))
                        }
                      >
                        <Text style={styles.pillText}>Get Update</Text>
                      </TouchableOpacity>
                      <TouchableOpacity
                        style={[styles.btnOutline, { flex: 1 }]}
                        onPress={() =>
                          mobileApi
                            .pcSetUpdateSchedule(baseUrl, !pcData.autoEnabled)
                            .then(refreshPc)
                            .catch((e) => setError(e instanceof Error ? e.message : 'Toggle failed'))
                        }
                      >
                        <Text style={styles.pillText}>Auto: {pcData.autoEnabled ? 'ON' : 'OFF'}</Text>
                      </TouchableOpacity>
                    </View>
                  </>
                )}
              </View>
            )}

            {tab === 'tasks' && (
              <View style={styles.card}>
                <Text style={styles.heading}>Tasks, Notes &amp; Memory</Text>
                <TextInput
                  style={styles.input}
                  placeholder="New task..."
                  placeholderTextColor="#64748b"
                  value={newTask}
                  onChangeText={setNewTask}
                />
                <TouchableOpacity
                  style={styles.btn}
                  onPress={() => {
                    if (!newTask.trim()) return;
                    mobileApi
                      .createTask(baseUrl, newTask.trim())
                      .then(() => {
                        setNewTask('');
                        refreshUserData();
                      })
                      .catch((e) => setError(e instanceof Error ? e.message : 'Task failed'));
                  }}
                >
                  <Text style={styles.btnText}>Add Task</Text>
                </TouchableOpacity>
                {tasks.map((t) => (
                  <TouchableOpacity
                    key={t.id}
                    style={styles.listItem}
                    onPress={() =>
                      mobileApi.toggleTask(baseUrl, t.id, !t.completed).then(refreshUserData)
                    }
                  >
                    <Text style={styles.bodyText}>
                      {t.completed ? '[x] ' : '[ ] '}
                      {t.title}
                    </Text>
                  </TouchableOpacity>
                ))}
                <Text style={styles.heading}>Notes</Text>
                <TextInput
                  style={styles.input}
                  placeholder="Note title..."
                  placeholderTextColor="#64748b"
                  value={noteTitle}
                  onChangeText={setNoteTitle}
                />
                <TextInput
                  style={styles.input}
                  placeholder="Note content..."
                  placeholderTextColor="#64748b"
                  value={noteBody}
                  onChangeText={setNoteBody}
                />
                <TouchableOpacity
                  style={styles.btnOutline}
                  onPress={() => {
                    if (!noteTitle.trim()) return;
                    mobileApi
                      .createNote(baseUrl, noteTitle.trim(), noteBody)
                      .then(() => {
                        setNoteTitle('');
                        setNoteBody('');
                        refreshUserData();
                      })
                      .catch((e) => setError(e instanceof Error ? e.message : 'Note failed'));
                  }}
                >
                  <Text style={styles.pillText}>Save Note</Text>
                </TouchableOpacity>
                {notes.map((n) => (
                  <View key={n.id} style={styles.listItem}>
                    <Text style={styles.bodyText}>{n.title}</Text>
                    <Text style={styles.meta}>{n.content}</Text>
                  </View>
                ))}
                <Text style={styles.heading}>Memory</Text>
                <TextInput
                  style={styles.input}
                  placeholder="Memory title..."
                  placeholderTextColor="#64748b"
                  value={memTitle}
                  onChangeText={setMemTitle}
                />
                <TextInput
                  style={styles.input}
                  placeholder="Content..."
                  placeholderTextColor="#64748b"
                  value={memContent}
                  onChangeText={setMemContent}
                />
                <TouchableOpacity
                  style={styles.btnOutline}
                  onPress={() => {
                    if (!memTitle.trim() || !memContent.trim()) return;
                    mobileApi
                      .createMemory(baseUrl, {
                        category: 'preference',
                        title: memTitle.trim(),
                        content: memContent.trim(),
                        tags: ['android'],
                      })
                      .then(() => {
                        setMemTitle('');
                        setMemContent('');
                        refreshUserData();
                      })
                      .catch((e) => setError(e instanceof Error ? e.message : 'Memory failed'));
                  }}
                >
                  <Text style={styles.pillText}>Save Memory</Text>
                </TouchableOpacity>
                {memories.map((m) => (
                  <View key={m.id} style={styles.listItem}>
                    <Text style={styles.bodyText}>{m.title}</Text>
                    <Text style={styles.meta}>{m.content}</Text>
                    <TouchableOpacity
                      onPress={() => mobileApi.deleteMemory(baseUrl, m.id).then(refreshUserData)}
                    >
                      <Text style={styles.dangerLink}>Delete</Text>
                    </TouchableOpacity>
                  </View>
                ))}
              </View>
            )}

            {tab === 'more' && (
              <View style={styles.card}>
                <Text style={styles.heading}>12-Agent Coordinator ({agents.length})</Text>
                <ScrollView horizontal showsHorizontalScrollIndicator={false}>
                  <View style={styles.row}>
                    {agents.map((a) => (
                      <TouchableOpacity
                        key={a.name}
                        style={[styles.pill, selectedAgent === a.name && styles.pillActive]}
                        onPress={() => setSelectedAgent(a.name)}
                      >
                        <Text style={styles.pillText}>{a.name}</Text>
                      </TouchableOpacity>
                    ))}
                  </View>
                </ScrollView>
                <TextInput
                  style={styles.input}
                  placeholder={`Prompt for ${selectedAgent}...`}
                  placeholderTextColor="#64748b"
                  value={agentPrompt}
                  onChangeText={setAgentPrompt}
                />
                <TouchableOpacity
                  style={styles.btn}
                  onPress={() =>
                    agentPrompt.trim() &&
                    mobileApi
                      .runAgent(baseUrl, selectedAgent, agentPrompt.trim())
                      .then(setAgentResult)
                      .catch((e) => setError(e instanceof Error ? e.message : 'Agent run failed'))
                  }
                >
                  <Text style={styles.btnText}>Run {selectedAgent}</Text>
                </TouchableOpacity>
                {agentResult && (
                  <View style={styles.replyBox}>
                    <Text style={styles.meta}>
                      {agentResult.agent_name} · {agentResult.status}
                    </Text>
                    <Text style={styles.bodyText}>{agentResult.summary}</Text>
                  </View>
                )}

                <Text style={styles.heading}>Account &amp; Devices</Text>
                <Text style={styles.bodyText}>
                  {user.full_name} ({user.email})
                </Text>
                <TextInput style={styles.input} value={baseUrl} onChangeText={setBaseUrl} />
                <TouchableOpacity
                  style={styles.btnOutline}
                  onPress={() =>
                    mobileApi
                      .registerDevice(baseUrl, 'Android Companion')
                      .then(() => {
                        setNotice('Android device registered.');
                        refreshUserData();
                      })
                      .catch((e) => setError(e instanceof Error ? e.message : 'Register failed'))
                  }
                >
                  <Text style={styles.pillText}>Register Android Device</Text>
                </TouchableOpacity>
                {devices.map((d) => (
                  <Text key={d.id} style={styles.meta}>
                    {d.name} ({d.platform})
                  </Text>
                ))}
                <TouchableOpacity style={styles.btnDanger} onPress={handleLogout}>
                  <Text style={[styles.btnText, { color: '#fff' }]}>Sign Out</Text>
                </TouchableOpacity>
              </View>
            )}
          </ScrollView>

          <View style={styles.tabBar}>
            {(['chat', 'team', 'brain', 'pc', 'tasks', 'more'] as Tab[]).map((t) => (
              <TouchableOpacity
                key={t}
                style={[styles.tabItem, tab === t && styles.tabActive]}
                onPress={() => setTab(t)}
              >
                <Text style={[styles.tabText, tab === t && { color: '#38bdf8' }]}>
                  {t.toUpperCase()}
                </Text>
              </TouchableOpacity>
            ))}
          </View>
        </>
      )}
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  root: { flex: 1, backgroundColor: '#090d14' },
  header: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    paddingHorizontal: 16,
    paddingVertical: 12,
    borderBottomWidth: 1,
    borderBottomColor: 'rgba(148,163,184,0.16)',
    backgroundColor: '#0c111b',
  },
  brandRow: { flexDirection: 'row', alignItems: 'center', gap: 10 },
  logoBadge: {
    width: 28,
    height: 28,
    borderRadius: 8,
    backgroundColor: 'rgba(14,165,233,0.18)',
    alignItems: 'center',
    justifyContent: 'center',
  },
  logoLetter: { color: '#38bdf8', fontWeight: '700', fontSize: 13 },
  brand: { color: '#f8fafc', fontSize: 15, fontWeight: '700' },
  subBrand: { color: '#64748b', fontSize: 10 },
  badge: { color: '#34d399', fontSize: 11, fontWeight: '600' },
  error: { backgroundColor: '#4c0519', color: '#fecdd3', padding: 10, fontSize: 12 },
  notice: { backgroundColor: '#0c2738', color: '#bae6fd', padding: 10, fontSize: 12 },
  content: { padding: 14 },
  card: {
    backgroundColor: '#0f1520',
    borderColor: 'rgba(148,163,184,0.16)',
    borderWidth: 1,
    borderRadius: 14,
    padding: 14,
    gap: 10,
  },
  heading: { color: '#f8fafc', fontSize: 14, fontWeight: '600', marginTop: 4 },
  input: {
    backgroundColor: '#090d14',
    color: '#f8fafc',
    borderColor: 'rgba(148,163,184,0.22)',
    borderWidth: 1,
    borderRadius: 10,
    padding: 10,
    fontSize: 13,
  },
  btn: {
    backgroundColor: '#0ea5e9',
    paddingVertical: 11,
    paddingHorizontal: 14,
    borderRadius: 10,
    alignItems: 'center',
  },
  btnDisabled: { opacity: 0.45 },
  btnDanger: {
    backgroundColor: '#e11d48',
    paddingVertical: 11,
    borderRadius: 10,
    alignItems: 'center',
    marginTop: 6,
  },
  btnOutline: {
    borderColor: 'rgba(148,163,184,0.3)',
    borderWidth: 1,
    paddingVertical: 9,
    paddingHorizontal: 12,
    borderRadius: 10,
    alignItems: 'center',
  },
  btnText: { color: '#020617', fontWeight: '700', fontSize: 13 },
  replyBox: { backgroundColor: '#090d14', borderRadius: 10, padding: 12, gap: 6 },
  listItem: { backgroundColor: '#090d14', borderRadius: 10, padding: 10, gap: 4 },
  bodyText: { color: '#e2e8f0', fontSize: 13 },
  meta: { color: '#94a3b8', fontSize: 11 },
  dangerLink: { color: '#fb7185', fontSize: 11, fontWeight: '600', marginTop: 2 },
  row: { flexDirection: 'row', flexWrap: 'wrap', gap: 6 },
  pill: {
    backgroundColor: '#111827',
    borderColor: 'rgba(148,163,184,0.22)',
    borderWidth: 1,
    borderRadius: 8,
    paddingHorizontal: 10,
    paddingVertical: 6,
  },
  pillActive: {
    backgroundColor: 'rgba(14,165,233,0.18)',
    borderColor: '#38bdf8',
  },
  pillText: { color: '#e2e8f0', fontSize: 11, fontWeight: '600' },
  tabBar: {
    flexDirection: 'row',
    borderTopWidth: 1,
    borderTopColor: 'rgba(148,163,184,0.16)',
    backgroundColor: '#0c111b',
  },
  tabItem: { flex: 1, alignItems: 'center', paddingVertical: 12 },
  tabActive: { backgroundColor: 'rgba(14,165,233,0.12)' },
  tabText: { color: '#94a3b8', fontSize: 10, fontWeight: '700' },
});
