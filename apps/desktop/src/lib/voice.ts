export interface SpeechRecognitionEventLike {
  resultIndex: number;
  results: {
    length: number;
    [index: number]: {
      isFinal: boolean;
      0: { transcript: string };
    };
  };
}

interface SpeechRecognitionInstance {
  continuous: boolean;
  interimResults: boolean;
  lang: string;
  onresult: ((ev: SpeechRecognitionEventLike) => void) | null;
  onerror: ((ev: { error: string }) => void) | null;
  onend: (() => void) | null;
  start: () => void;
  stop: () => void;
}

type SpeechRecognitionCtor = new () => SpeechRecognitionInstance;

function getSpeechRecognitionCtor(): SpeechRecognitionCtor | null {
  const win = window as unknown as {
    SpeechRecognition?: SpeechRecognitionCtor;
    webkitSpeechRecognition?: SpeechRecognitionCtor;
  };
  return win.SpeechRecognition || win.webkitSpeechRecognition || null;
}

export function isSpeechRecognitionSupported(): boolean {
  return getSpeechRecognitionCtor() !== null;
}

export function isSpeechSynthesisSupported(): boolean {
  return typeof window !== 'undefined' && 'speechSynthesis' in window;
}

export function getAvailableVoices(): SpeechSynthesisVoice[] {
  if (!isSpeechSynthesisSupported()) return [];
  return window.speechSynthesis.getVoices();
}

export async function getAudioInputDevices(): Promise<MediaDeviceInfo[]> {
  if (!navigator.mediaDevices?.enumerateDevices) return [];
  try {
    const devices = await navigator.mediaDevices.enumerateDevices();
    return devices.filter((d) => d.kind === 'audioinput');
  } catch {
    return [];
  }
}

export function speakText(
  text: string,
  options: {
    voiceURI?: string;
    lang?: string;
    rate?: number;
    onStart?: () => void;
    onEnd?: () => void;
  } = {}
): void {
  if (!isSpeechSynthesisSupported()) {
    options.onEnd?.();
    return;
  }
  window.speechSynthesis.cancel();
  const clean = text.replace(/[*_`#]/g, '').replace(/\[.*?\]/g, '').trim();
  if (!clean) {
    options.onEnd?.();
    return;
  }
  const utterance = new SpeechSynthesisUtterance(clean);
  utterance.rate = options.rate ?? 1.02;
  utterance.pitch = 0.96;
  if (options.lang) {
    utterance.lang = options.lang;
  }

  if (options.voiceURI) {
    const matched = window.speechSynthesis.getVoices().find((v) => v.voiceURI === options.voiceURI);
    if (matched) utterance.voice = matched;
  }
  utterance.onstart = () => options.onStart?.();
  utterance.onend = () => options.onEnd?.();
  utterance.onerror = () => options.onEnd?.();
  window.speechSynthesis.speak(utterance);
}

export function stopSpeaking(): void {
  if (isSpeechSynthesisSupported()) {
    window.speechSynthesis.cancel();
  }
}

export function startRecognition(handlers: {
  onTranscript: (text: string, isFinal: boolean) => void;
  onError: (err: string) => void;
  onEnd: () => void;
  lang?: string;
  continuous?: boolean;
}): (() => void) | null {
  const Ctor = getSpeechRecognitionCtor();
  if (!Ctor) {
    handlers.onError('Speech recognition is not supported in this browser/webview.');
    return null;
  }

  const rec = new Ctor();
  rec.continuous = handlers.continuous ?? false;
  rec.interimResults = true;
  rec.lang = handlers.lang || 'en-IN';

  rec.onresult = (event) => {
    let finalText = '';
    let interimText = '';
    for (let i = event.resultIndex; i < event.results.length; i += 1) {
      const piece = event.results[i][0].transcript;
      if (event.results[i].isFinal) {
        finalText += piece;
      } else {
        interimText += piece;
      }
    }
    if (finalText) handlers.onTranscript(finalText.trim(), true);
    else if (interimText) handlers.onTranscript(interimText.trim(), false);
  };

  rec.onerror = (e) => {
    handlers.onError(e.error || 'Voice capture error');
  };

  rec.onend = () => {
    handlers.onEnd();
  };

  rec.start();
  return () => {
    try {
      rec.stop();
    } catch {
      // ignore if already stopped
    }
  };
}
