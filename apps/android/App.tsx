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
  type AgentDescriptor,
  type AgentRunResult,
  type AIModeId,
  type DeviceItem,
  type HealthInfo,
  type LanguagePref,
  type MemoryItem,
  type NoteItem,
  type TaskItem,
  type UserProfile,
} from './src/api';

WebBrowser.maybeCompleteAuthSession();

type Tab = 'chat' | 'tasks' | 'memory' | 'agents' | 'settings';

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
      const [t, n, m, d] = await Promise.all([
        mobileApi.listTasks(baseUrl),
        mobileApi.listNotes(baseUrl),
        mobileApi.listMemories(baseUrl),
        mobileApi.listDevices(baseUrl),
      ]);
      setTasks(t);
      setNotes(n);
      setMemories(m);
      setDevices(d);
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Failed to sync user data.');
    }
  }, [baseUrl, user]);

  useEffect(() => {
    refreshHealth();
  }, [refreshHealth]);

  useEffect(() => {
    if (user) {
      refreshUserData();
    }
  }, [user, refreshUserData]);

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
      setNotice('Analyzing image via :8000/api/v1/vision/analyze...');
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
    setTasks([]);
    setNotes([]);
    setMemories([]);
    setDevices([]);
  };

  return (
    <SafeAreaView style={styles.root}>
      <StatusBar style="light" />
      <View style={styles.header}>
        <Text style={styles.brand}>JOHN AI</Text>
        <Text style={styles.badge}>
          {health ? `${health.status.toUpperCase()} • ${health.password_hash_backend}` : 'OFFLINE'}
        </Text>
      </View>

      {error ? <Text style={styles.error}>{error}</Text> : null}
      {notice ? <Text style={styles.notice}>{notice}</Text> : null}

      {!user ? (
        <ScrollView contentContainerStyle={styles.content}>
          <View style={styles.card}>
            <Text style={styles.heading}>Unified Mobile Access (:8000)</Text>
            <Text style={styles.meta}>
              Default Android Emulator URL: http://10.0.2.2:8000 (on a physical phone use your Windows PC LAN IP).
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
              <Text style={styles.pillText}>Refresh Backend Status</Text>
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
              Uses Google OAuth 2.0 ID-token verification via POST /api/v1/auth/google and encrypted
              SecureStore session storage. Push-to-talk only — no hidden background listening.
            </Text>
          </View>
        </ScrollView>
      ) : (
        <>
          <ScrollView contentContainerStyle={styles.content}>
            {tab === 'chat' && (
              <View style={styles.card}>
                <Text style={styles.heading}>Command Chat • 10 Modes • తెలుగు / English</Text>
                <ScrollView horizontal showsHorizontalScrollIndicator={false}>
                  <View style={styles.row}>
                    {AI_MODES.map((m) => (
                      <TouchableOpacity
                        key={m}
                        style={[styles.pill, mode === m && styles.pillActive]}
                        onPress={() => setMode(m)}
                      >
                        <Text style={styles.pillText}>{m.toUpperCase()}</Text>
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
                  placeholder="Ask JOHN in English, Telugu, or Roman Telugu..."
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
                    <Text style={styles.pillText}>{selectedImageUri ? 'Image Attached' : 'Attach Image'}</Text>
                  </TouchableOpacity>
                </View>
                {reply && (
                  <View style={styles.replyBox}>
                    <Text style={styles.meta}>
                      {reply.mode} • {reply.lang} • {reply.provider}
                    </Text>
                    <Text style={styles.bodyText}>{reply.text}</Text>
                    <TouchableOpacity style={styles.btnOutline} onPress={handleSpeak}>
                      <Text style={styles.pillText}>Speak Reply</Text>
                    </TouchableOpacity>
                  </View>
                )}
              </View>
            )}

            {tab === 'tasks' && (
              <View style={styles.card}>
                <Text style={styles.heading}>Synced Tasks &amp; Notes</Text>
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
                    <Text style={styles.meta}>{t.priority}</Text>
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
              </View>
            )}

            {tab === 'memory' && (
              <View style={styles.card}>
                <Text style={styles.heading}>User-Approved Memory</Text>
                <TextInput
                  style={styles.input}
                  placeholder="Memory title..."
                  placeholderTextColor="#64748b"
                  value={memTitle}
                  onChangeText={setMemTitle}
                />
                <TextInput
                  style={styles.input}
                  placeholder="Approved memory content..."
                  placeholderTextColor="#64748b"
                  value={memContent}
                  onChangeText={setMemContent}
                />
                <TouchableOpacity
                  style={styles.btn}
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
                  <Text style={styles.btnText}>Save Memory</Text>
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

            {tab === 'agents' && (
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
                  onPress={() => {
                    if (!agentPrompt.trim()) return;
                    mobileApi
                      .runAgent(baseUrl, selectedAgent, agentPrompt.trim())
                      .then(setAgentResult)
                      .catch((e) => setError(e instanceof Error ? e.message : 'Agent run failed'));
                  }}
                >
                  <Text style={styles.btnText}>Run {selectedAgent}</Text>
                </TouchableOpacity>
                {agentResult && (
                  <View style={styles.replyBox}>
                    <Text style={styles.meta}>
                      {agentResult.agent_name} • {agentResult.status}
                    </Text>
                    <Text style={styles.bodyText}>{agentResult.summary}</Text>
                  </View>
                )}
              </View>
            )}

            {tab === 'settings' && (
              <View style={styles.card}>
                <Text style={styles.heading}>Account, Sync &amp; Devices</Text>
                <Text style={styles.bodyText}>
                  {user.full_name} ({user.email})
                </Text>
                <TextInput style={styles.input} value={baseUrl} onChangeText={setBaseUrl} />
                <TouchableOpacity
                  style={styles.btn}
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
                  <Text style={styles.btnText}>Register Android Device</Text>
                </TouchableOpacity>
                {devices.map((d) => (
                  <View key={d.id} style={styles.listItem}>
                    <Text style={styles.bodyText}>
                      {d.name} ({d.platform})
                    </Text>
                    <Text style={styles.meta}>{d.last_seen_at}</Text>
                  </View>
                ))}
                <TouchableOpacity style={styles.btnDanger} onPress={handleLogout}>
                  <Text style={styles.btnText}>Sign Out</Text>
                </TouchableOpacity>
              </View>
            )}
          </ScrollView>

          <View style={styles.tabBar}>
            {(['chat', 'tasks', 'memory', 'agents', 'settings'] as Tab[]).map((t) => (
              <TouchableOpacity
                key={t}
                style={[styles.tabItem, tab === t && styles.tabActive]}
                onPress={() => setTab(t)}
              >
                <Text style={styles.tabText}>{t.toUpperCase()}</Text>
              </TouchableOpacity>
            ))}
          </View>
        </>
      )}
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  root: { flex: 1, backgroundColor: '#040914' },
  header: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    padding: 16,
    borderBottomWidth: 1,
    borderBottomColor: 'rgba(56,189,248,0.2)',
  },
  brand: { color: '#67e8f9', fontSize: 18, fontWeight: '700', letterSpacing: 4 },
  badge: { color: '#34d399', fontSize: 10, fontWeight: '600' },
  error: { backgroundColor: '#4c0519', color: '#fecdd3', padding: 10, fontSize: 12 },
  notice: { backgroundColor: '#083344', color: '#a5f3fc', padding: 10, fontSize: 12 },
  content: { padding: 16 },
  card: {
    backgroundColor: 'rgba(15,23,42,0.88)',
    borderColor: 'rgba(56,189,248,0.22)',
    borderWidth: 1,
    borderRadius: 14,
    padding: 16,
    gap: 10,
  },
  heading: { color: '#a5f3fc', fontSize: 14, fontWeight: '700' },
  input: {
    backgroundColor: '#020617',
    color: '#f8fafc',
    borderColor: 'rgba(56,189,248,0.3)',
    borderWidth: 1,
    borderRadius: 10,
    padding: 10,
    fontSize: 13,
  },
  btn: {
    backgroundColor: '#06b6d4',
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
  },
  btnOutline: {
    borderColor: 'rgba(56,189,248,0.4)',
    borderWidth: 1,
    paddingVertical: 9,
    paddingHorizontal: 12,
    borderRadius: 10,
    alignItems: 'center',
  },
  btnText: { color: '#020617', fontWeight: '700', fontSize: 13 },
  replyBox: { backgroundColor: '#020617', borderRadius: 10, padding: 12, gap: 6 },
  listItem: { backgroundColor: '#020617', borderRadius: 8, padding: 10, gap: 4 },
  bodyText: { color: '#e2e8f0', fontSize: 13 },
  meta: { color: '#94a3b8', fontSize: 11 },
  dangerLink: { color: '#fb7185', fontSize: 11, fontWeight: '600', marginTop: 2 },
  row: { flexDirection: 'row', flexWrap: 'wrap', gap: 6 },
  pill: {
    backgroundColor: 'rgba(15,23,42,0.9)',
    borderColor: 'rgba(56,189,248,0.25)',
    borderWidth: 1,
    borderRadius: 8,
    paddingHorizontal: 10,
    paddingVertical: 6,
  },
  pillActive: {
    backgroundColor: 'rgba(6,182,212,0.28)',
    borderColor: '#22d3ee',
  },
  pillText: { color: '#a5f3fc', fontSize: 11, fontWeight: '600' },
  tabBar: {
    flexDirection: 'row',
    borderTopWidth: 1,
    borderTopColor: 'rgba(56,189,248,0.2)',
    backgroundColor: '#020617',
  },
  tabItem: { flex: 1, alignItems: 'center', paddingVertical: 13 },
  tabActive: { backgroundColor: 'rgba(6,182,212,0.16)' },
  tabText: { color: '#cbd5e1', fontSize: 10, fontWeight: '700' },
});
