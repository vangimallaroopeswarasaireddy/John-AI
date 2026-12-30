import { useCallback, useEffect, useRef, useState } from 'react';
import { Mic, MicOff, Radio, Send, Square, Volume2, VolumeX } from 'lucide-react';
import { api } from '../lib/api';
import {
  isSpeechRecognitionSupported,
  speakText,
  startRecognition,
  stopSpeaking,
} from '../lib/voice';
import { JohnCore } from './JohnCore';
import { MessageBody } from './MessageBody';
import { Waveform } from './Waveform';
import type { AIModeId, AIProviderId, AssistantState, LanguagePref } from '../types';

type VoiceLocale = 'en-IN' | 'te-IN' | 'en-US';

interface VoiceTurn {
  id: number;
  role: 'user' | 'assistant';
  text: string;
  locale: string;
  meta?: string;
  timestamp: string;
}

interface VoiceViewProps {
  selectedProvider: AIProviderId;
  selectedModel: string;
  selectedMode: AIModeId;
  selectedLanguage: LanguagePref;
  voiceURI: string;
  ownerName?: string;
}

const WAKE_RE = /\b(?:hi|hey|hello|ok|namaskaram)?\s*(?:john|zan|jaun|జాన్)\b[,:\s]*/i;

export function VoiceView({
  selectedProvider,
  selectedModel,
  selectedMode,
  selectedLanguage,
  voiceURI,
  ownerName = 'Roopeswara',
}: VoiceViewProps) {
  const [locale, setLocale] = useState<VoiceLocale>(selectedLanguage === 'te' ? 'te-IN' : 'en-IN');
  const [handsFree, setHandsFree] = useState(false);
  const [requireWakePhrase, setRequireWakePhrase] = useState(true);
  const [speakReplies, setSpeakReplies] = useState(false);
  const [routeState, setRouteState] = useState<AssistantState>('idle');
  const [interim, setInterim] = useState('');
  const [typedText, setTypedText] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [convId, setConvId] = useState<number | null>(null);
  const [turns, setTurns] = useState<VoiceTurn[]>([]);

  const stopRecRef = useRef<(() => void) | null>(null);
  const handsFreeRef = useRef(handsFree);
  const localeRef = useRef(locale);
  const busyRef = useRef(false);
  const turnIdRef = useRef(1);
  const endRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    handsFreeRef.current = handsFree;
  }, [handsFree]);

  useEffect(() => {
    localeRef.current = locale;
  }, [locale]);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [turns, interim]);

  const stopListening = useCallback(() => {
    handsFreeRef.current = false;
    setHandsFree(false);
    stopRecRef.current?.();
    stopRecRef.current = null;
    stopSpeaking();
    setInterim('');
    setRouteState('idle');
  }, []);

  useEffect(() => {
    return () => {
      stopRecRef.current?.();
      stopSpeaking();
    };
  }, []);

  const appendTurn = (role: 'user' | 'assistant', text: string, meta?: string) => {
    const id = turnIdRef.current++;
    setTurns((prev) => [
      ...prev,
      {
        id,
        role,
        text,
        locale: localeRef.current,
        meta,
        timestamp: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }),
      },
    ]);
  };

  const dispatchPrompt = useCallback(
    async (rawText: string) => {
      const cleaned = rawText.trim();
      if (!cleaned || busyRef.current) return;
      busyRef.current = true;
      setError(null);
      setInterim('');
      appendTurn('user', cleaned);
      setRouteState('thinking');

      const started = performance.now();
      const targetLang: LanguagePref =
        localeRef.current === 'te-IN' ? 'te' : selectedLanguage === 'auto' ? 'auto' : selectedLanguage;

      const replyId = turnIdRef.current++;
      let replyText = '';
      let replyProvider: string = selectedProvider;
      let replyLang: string = targetLang;
      setTurns((prev) => [
        ...prev,
        {
          id: replyId,
          role: 'assistant',
          text: '',
          locale: localeRef.current,
          timestamp: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }),
        },
      ]);

      try {
        await api.streamChat(
          {
            message: cleaned,
            conversation_id: convId,
            provider: selectedProvider,
            model: selectedModel,
            mode: selectedMode === 'auto' ? 'voice' : selectedMode,
            language: targetLang,
          },
          {
            onMeta: (meta) => {
              setConvId(meta.conversation_id);
              replyProvider = meta.provider || selectedProvider;
              if (meta.detected_language) replyLang = meta.detected_language;
            },
            onDelta: (chunk) => {
              replyText += chunk;
              setTurns((prev) =>
                prev.map((t) => (t.id === replyId ? { ...t, text: replyText } : t))
              );
            },
            onDone: (done) => {
              setConvId(done.conversation_id);
              replyProvider = done.provider || replyProvider;
              if (done.detected_language) replyLang = done.detected_language;
            },
          }
        );
        const elapsedMs = Math.round(performance.now() - started);
        const finalText = replyText.trim() || '(No response)';
        setTurns((prev) =>
          prev.map((t) =>
            t.id === replyId
              ? { ...t, text: finalText, meta: `${replyProvider} · ${replyLang} · ${elapsedMs} ms` }
              : t
          )
        );

        if (speakReplies && localeRef.current !== 'te-IN') {
          setRouteState('speaking');
          speakText(finalText, {
            voiceURI,
            lang: localeRef.current,
            onEnd: () => setRouteState(handsFreeRef.current ? 'listening' : 'idle'),
          });
        } else {
          setRouteState(handsFreeRef.current ? 'listening' : 'idle');
        }
      } catch (err) {
        const msg = err instanceof Error ? err.message : 'Voice request failed.';
        setTurns((prev) => prev.filter((t) => t.id !== replyId || t.text.length > 0));
        setError(msg);
        setRouteState('error');
      } finally {
        busyRef.current = false;
      }
    },
    [convId, selectedLanguage, selectedMode, selectedModel, selectedProvider, speakReplies, voiceURI]
  );

  const beginRecognition = useCallback(
    (continuousMode: boolean) => {
      if (!isSpeechRecognitionSupported()) {
        setError(
          'Browser Web Speech API is unavailable here. Use the desktop hotkey (scripts/start_hotkey.ps1) for local Whisper STT.'
        );
        return;
      }
      setError(null);
      stopRecRef.current?.();
      setRouteState('listening');

      const stop = startRecognition({
        lang: localeRef.current,
        continuous: continuousMode,
        onTranscript: (text, isFinal) => {
          if (!isFinal) {
            setInterim(text);
            return;
          }
          setInterim('');
          if (continuousMode && requireWakePhrase) {
            if (!WAKE_RE.test(text)) {
              return;
            }
            const stripped = text.replace(WAKE_RE, '').trim();
            if (!stripped) {
              const greeting = `Hi ${ownerName}, listening.`;
              appendTurn('assistant', greeting, 'wake-phrase');
              if (speakReplies && localeRef.current !== 'te-IN') {
                speakText(greeting, { voiceURI, lang: localeRef.current });
              }
              return;
            }
            void dispatchPrompt(stripped);
            return;
          }
          void dispatchPrompt(text);
        },
        onError: (err) => {
          if (err === 'no-speech' && continuousMode && handsFreeRef.current) {
            return;
          }
          setError(`Mic error: ${err}`);
          setRouteState('idle');
        },
        onEnd: () => {
          if (continuousMode && handsFreeRef.current) {
            window.setTimeout(() => {
              if (handsFreeRef.current) {
                beginRecognition(true);
              }
            }, 250);
          } else {
            stopRecRef.current = null;
            if (!busyRef.current) setRouteState('idle');
          }
        },
      });
      stopRecRef.current = stop;
    },
    [dispatchPrompt, ownerName, requireWakePhrase, speakReplies, voiceURI]
  );

  const togglePushToTalk = () => {
    if (routeState === 'listening' && !handsFree) {
      stopRecRef.current?.();
      stopRecRef.current = null;
      setRouteState('idle');
      return;
    }
    setHandsFree(false);
    handsFreeRef.current = false;
    beginRecognition(false);
  };

  const toggleHandsFree = () => {
    if (handsFree) {
      stopListening();
      return;
    }
    setHandsFree(true);
    handsFreeRef.current = true;
    beginRecognition(true);
  };

  const handleSendTyped = (e: React.FormEvent) => {
    e.preventDefault();
    if (!typedText.trim()) return;
    const msg = typedText;
    setTypedText('');
    void dispatchPrompt(msg);
  };

  return (
    <div className="grid h-full grid-cols-1 gap-5 xl:grid-cols-12">
      {/* Left Control Column */}
      <section className="glass-panel flex flex-col justify-between rounded-2xl p-5 xl:col-span-4">
        <div className="space-y-4">
          <div className="flex items-center justify-between">
            <div>
              <h2 className="text-sm font-semibold text-white">Live Voice Studio</h2>
              <p className="text-[11px] text-slate-400">
                Telugu, English &amp; Tenglish conversation
              </p>
            </div>
            <span
              className={`rounded-full px-2 py-0.5 font-mono text-[10px] ${
                handsFree
                  ? 'bg-emerald-500/15 text-emerald-300 ring-1 ring-emerald-500/30'
                  : routeState === 'listening'
                  ? 'bg-sky-500/15 text-sky-300 ring-1 ring-sky-500/30'
                  : 'bg-slate-800 text-slate-400'
              }`}
            >
              {handsFree ? 'HANDS-FREE' : routeState.toUpperCase()}
            </span>
          </div>

          <div className="flex flex-col items-center py-2">
            <JohnCore state={routeState} size={148} />
            <div className="mt-3">
              <Waveform state={routeState} />
            </div>
          </div>

          <div className="space-y-2.5 text-xs">
            <div>
              <label className="mb-1 block text-[10px] uppercase tracking-wider text-slate-500">
                Speech Input Language
              </label>
              <select
                value={locale}
                onChange={(e) => setLocale(e.target.value as VoiceLocale)}
                className="w-full rounded-lg border border-slate-700/80 bg-slate-900 px-3 py-2 text-xs text-slate-200 outline-none focus:border-sky-500"
              >
                <option value="en-IN">English + Tenglish (en-IN)</option>
                <option value="te-IN">తెలుగు — Telugu (te-IN)</option>
                <option value="en-US">English US (en-US)</option>
              </select>
            </div>

            <label className="flex cursor-pointer items-center justify-between rounded-lg border border-slate-800 bg-slate-900/60 px-3 py-2">
              <span className="text-slate-300">Require &quot;Hey JOHN&quot; wake phrase</span>
              <input
                type="checkbox"
                checked={requireWakePhrase}
                onChange={(e) => setRequireWakePhrase(e.target.checked)}
                className="accent-sky-500"
              />
            </label>

            <button
              type="button"
              onClick={() => {
                if (speakReplies) stopSpeaking();
                setSpeakReplies((v) => !v);
              }}
              className={`flex w-full items-center justify-between rounded-lg border px-3 py-2 transition ${
                speakReplies
                  ? 'border-sky-500/40 bg-sky-500/15 text-sky-200'
                  : 'border-slate-800 bg-slate-900/60 text-slate-400 hover:text-slate-200'
              }`}
            >
              <span>Spoken Replies (TTS)</span>
              <span className="inline-flex items-center gap-1 font-mono text-[10px]">
                {speakReplies ? (
                  <>
                    <Volume2 className="h-3.5 w-3.5" /> ON
                  </>
                ) : (
                  <>
                    <VolumeX className="h-3.5 w-3.5" /> SILENT
                  </>
                )}
              </span>
            </button>
          </div>
        </div>

        <div className="mt-4 space-y-2">
          <div className="grid grid-cols-2 gap-2">
            <button
              type="button"
              onClick={togglePushToTalk}
              className={`flex items-center justify-center gap-1.5 rounded-xl px-3 py-2.5 text-xs font-semibold transition ${
                routeState === 'listening' && !handsFree
                  ? 'bg-sky-400 text-slate-950'
                  : 'border border-slate-700 bg-slate-900 text-slate-200 hover:border-sky-500/60 hover:text-white'
              }`}
            >
              {routeState === 'listening' && !handsFree ? (
                <>
                  <MicOff className="h-4 w-4" /> Stop Mic
                </>
              ) : (
                <>
                  <Mic className="h-4 w-4" /> Push to Talk
                </>
              )}
            </button>

            <button
              type="button"
              onClick={toggleHandsFree}
              className={`flex items-center justify-center gap-1.5 rounded-xl px-3 py-2.5 text-xs font-semibold transition ${
                handsFree
                  ? 'bg-emerald-500 text-slate-950'
                  : 'border border-emerald-500/35 bg-emerald-950/30 text-emerald-200 hover:bg-emerald-500/20'
              }`}
            >
              {handsFree ? (
                <>
                  <Square className="h-3.5 w-3.5" /> Stop Loop
                </>
              ) : (
                <>
                  <Radio className="h-4 w-4" /> Hands-Free
                </>
              )}
            </button>
          </div>
          <p className="text-[10px] leading-relaxed text-slate-500">
            For system-wide <span className="font-mono text-slate-400">Ctrl+Shift+Space</span>{' '}
            local Whisper + instant Chrome/Firefox launching, run{' '}
            <span className="font-mono text-slate-400">.\scripts\start_hotkey.ps1</span>.
          </p>
        </div>
      </section>

      {/* Right Transcript Panel */}
      <section className="glass-panel flex min-h-0 flex-col rounded-2xl xl:col-span-8">
        <div className="flex items-center justify-between border-b border-slate-800/80 px-5 py-3">
          <div>
            <div className="text-xs font-semibold text-white">Live Conversation Transcript</div>
            <div className="text-[10px] text-slate-500">
              {selectedProvider} · {selectedModel} · Hello, {ownerName}
            </div>
          </div>
          {turns.length > 0 && (
            <button
              type="button"
              onClick={() => {
                setTurns([]);
                setConvId(null);
              }}
              className="rounded-lg border border-slate-800 px-2.5 py-1 text-[11px] text-slate-400 hover:border-slate-600 hover:text-slate-200"
            >
              Clear
            </button>
          )}
        </div>

        <div className="min-h-0 flex-1 space-y-3 overflow-y-auto px-5 py-4">
          {turns.length === 0 && !interim && (
            <div className="flex h-full flex-col items-center justify-center text-center">
              <div className="text-sm font-semibold text-white">Ready to listen, {ownerName}</div>
              <p className="mt-1.5 max-w-md text-xs text-slate-400">
                Click <strong className="text-slate-200">Push to Talk</strong> for one turn, or{' '}
                <strong className="text-emerald-300">Hands-Free</strong> and say{' '}
                <span className="font-mono text-sky-300">&quot;Hey JOHN, ...&quot;</span> in
                English or Telugu. Replies stay silent unless TTS is turned ON.
              </p>
            </div>
          )}

          {turns.map((turn) => (
            <div
              key={turn.id}
              className={`flex ${turn.role === 'user' ? 'justify-end' : 'justify-start'}`}
            >
              <div
                className={`max-w-[84%] rounded-2xl px-4 py-3 text-[13px] leading-relaxed ${
                  turn.role === 'user'
                    ? 'bg-sky-500/15 text-slate-100 ring-1 ring-sky-500/25'
                    : 'border border-slate-800/90 bg-slate-900/75 text-slate-200'
                }`}
              >
                <div className="mb-1 flex items-center justify-between gap-3 text-[10px] text-slate-500">
                  <span className="font-medium text-slate-300">
                    {turn.role === 'user' ? ownerName : 'JOHN'}
                  </span>
                  <span className="font-mono">
                    {turn.meta ? `${turn.meta} · ` : ''}
                    {turn.timestamp}
                  </span>
                </div>
                {turn.role === 'assistant' ? (
                  <MessageBody content={turn.text} />
                ) : (
                  <div>{turn.text}</div>
                )}
              </div>
            </div>
          ))}

          {interim && (
            <div className="flex justify-end">
              <div className="max-w-[80%] rounded-2xl border border-dashed border-sky-500/40 bg-sky-950/20 px-4 py-2 text-xs italic text-sky-200">
                {interim}…
              </div>
            </div>
          )}
          <div ref={endRef} />
        </div>

        {error && (
          <div className="mx-4 mb-2 rounded-lg border border-rose-500/35 bg-rose-950/35 px-3 py-2 text-xs text-rose-200">
            {error}
          </div>
        )}

        <form
          onSubmit={handleSendTyped}
          className="flex items-center gap-2 border-t border-slate-800/80 p-3"
        >
          <input
            value={typedText}
            onChange={(e) => setTypedText(e.target.value)}
            placeholder="Or type a Telugu / English test prompt…"
            className="h-10 flex-1 rounded-xl border border-slate-700/80 bg-slate-900/90 px-4 text-[13px] text-slate-100 placeholder-slate-500 outline-none focus:border-sky-500"
          />
          <button
            type="submit"
            disabled={!typedText.trim() || routeState === 'thinking'}
            className="flex h-10 items-center gap-1.5 rounded-xl bg-sky-500 px-4 text-xs font-semibold text-slate-950 transition hover:bg-sky-400 disabled:opacity-40"
          >
            <Send className="h-3.5 w-3.5" /> Send
          </button>
        </form>
      </section>
    </div>
  );
}
