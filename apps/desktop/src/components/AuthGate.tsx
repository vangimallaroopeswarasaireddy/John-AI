import { useEffect, useRef, useState } from 'react';
import { RefreshCw, ShieldAlert } from 'lucide-react';
import { api } from '../lib/api';
import type { UserProfile } from '../types';
import { JohnCore } from './JohnCore';

interface AuthGateProps {
  onAuthenticated: (user: UserProfile) => void;
  backendOnline: boolean;
  googleClientId?: string;
  onRetryConnection?: () => void;
}

function GoogleMark() {
  return (
    <svg className="h-4 w-4 shrink-0" viewBox="0 0 24 24" aria-hidden="true">
      <path
        fill="#4285F4"
        d="M23.49 12.27c0-.79-.07-1.54-.19-2.27H12v4.51h6.47c-.29 1.48-1.14 2.73-2.4 3.58v3h3.86c2.26-2.09 3.56-5.17 3.56-8.82z"
      />
      <path
        fill="#34A853"
        d="M12 24c3.24 0 5.95-1.08 7.93-2.91l-3.86-3c-1.08.72-2.45 1.16-4.07 1.16-3.13 0-5.78-2.11-6.73-4.96H1.29v3.09C3.26 21.3 7.31 24 12 24z"
      />
      <path
        fill="#FBBC05"
        d="M5.27 14.29c-.25-.72-.38-1.49-.38-2.29s.14-1.57.38-2.29V6.62H1.29C.47 8.24 0 10.06 0 12s.47 3.76 1.29 5.38l3.98-3.09z"
      />
      <path
        fill="#EA4335"
        d="M12 4.75c1.77 0 3.35.61 4.6 1.8l3.42-3.42C17.95 1.19 15.24 0 12 0 7.31 0 3.26 2.7 1.29 6.62l3.98 3.09c.95-2.85 3.6-4.96 6.73-4.96z"
      />
    </svg>
  );
}

export function AuthGate({
  onAuthenticated,
  backendOnline,
  googleClientId,
  onRetryConnection,
}: AuthGateProps) {
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [gsiReady, setGsiReady] = useState(false);
  const [gsiTimedOut, setGsiTimedOut] = useState(false);
  const buttonContainerRef = useRef<HTMLDivElement | null>(null);
  const onAuthenticatedRef = useRef(onAuthenticated);
  onAuthenticatedRef.current = onAuthenticated;

  const resolvedClientId = (
    googleClientId ||
    import.meta.env.VITE_GOOGLE_CLIENT_ID ||
    ''
  ).trim();

  useEffect(() => {
    if (!resolvedClientId || !backendOnline) {
      setGsiReady(false);
      setGsiTimedOut(false);
      return;
    }

    let cancelled = false;
    let attempts = 0;
    const maxAttempts = 40;

    const mountGoogleButton = () => {
      if (cancelled) return;
      const googleId = window.google?.accounts?.id;
      const container = buttonContainerRef.current;

      if (!googleId || !container) {
        attempts += 1;
        if (attempts >= maxAttempts) {
          setGsiTimedOut(true);
          setError('Google Identity Services could not load. Check your internet connection.');
          return;
        }
        window.setTimeout(mountGoogleButton, 200);
        return;
      }

      setGsiTimedOut(false);
      setError(null);
      googleId.initialize({
        client_id: resolvedClientId,
        callback: async (response) => {
          if (!response.credential) {
            setError('Google did not return a valid sign-in credential.');
            return;
          }
          setLoading(true);
          setError(null);
          try {
            const res = await api.googleLogin(response.credential);
            onAuthenticatedRef.current(res.user);
          } catch (err) {
            setError(err instanceof Error ? err.message : 'Google sign-in failed.');
          } finally {
            setLoading(false);
          }
        },
        cancel_on_tap_outside: true,
      });

      container.innerHTML = '';
      googleId.renderButton(container, {
        theme: 'filled_black',
        size: 'large',
        shape: 'rectangular',
        text: 'continue_with',
        logo_alignment: 'left',
        width: 320,
      });
      setGsiReady(true);
    };

    mountGoogleButton();

    return () => {
      cancelled = true;
    };
  }, [resolvedClientId, backendOnline]);

  return (
    <div className="hud-grid flex min-h-screen items-center justify-center p-6">
      <div className="glass-panel-strong w-full max-w-[400px] rounded-2xl px-8 py-9">
        <div className="flex flex-col items-center">
          <JohnCore state={loading ? 'thinking' : backendOnline ? 'idle' : 'error'} size={116} />
          <h1 className="mt-4 text-2xl font-semibold tracking-tight text-white">JOHN AI</h1>
          <p className="mt-1 text-center text-sm text-slate-400">
            Personal AI workspace &amp; local PC assistant
          </p>
          <div className="mt-4 inline-flex items-center gap-2 rounded-full border border-slate-700/70 bg-slate-900/70 px-3 py-1 text-xs text-slate-300">
            <span
              className={`h-1.5 w-1.5 rounded-full ${
                backendOnline ? 'bg-emerald-400' : 'bg-rose-400'
              }`}
            />
            {backendOnline ? 'Connected · 127.0.0.1:8000' : 'Backend offline'}
          </div>
        </div>

        <div className="mt-7 flex flex-col items-center">
          {resolvedClientId && backendOnline ? (
            <>
              <div
                ref={buttonContainerRef}
                className="flex min-h-[44px] w-full items-center justify-center"
              />
              {!gsiReady && !gsiTimedOut && (
                <p className="mt-2.5 text-xs text-slate-400">Loading Google Sign-In…</p>
              )}
              {loading && (
                <p className="mt-3 text-xs font-medium text-sky-300">
                  Verifying your Google account…
                </p>
              )}
            </>
          ) : (
            <>
              <button
                type="button"
                disabled
                className="flex h-11 w-full max-w-[320px] cursor-not-allowed items-center justify-center gap-3 rounded-lg border border-slate-700 bg-slate-900 px-5 text-sm font-medium text-slate-300 opacity-75"
              >
                <GoogleMark />
                <span>Continue with Google</span>
              </button>

              {!resolvedClientId && (
                <div className="mt-4 w-full rounded-xl border border-amber-500/30 bg-amber-950/20 p-3.5 text-left text-xs leading-relaxed text-amber-100/90">
                  <div className="mb-1 flex items-center gap-1.5 font-medium text-amber-300">
                    <ShieldAlert className="h-3.5 w-3.5 shrink-0" />
                    Google Client ID required
                  </div>
                  <p className="text-amber-100/75">
                    Set <code className="rounded bg-slate-950 px-1 py-0.5 font-mono text-[11px]">GOOGLE_CLIENT_ID</code> in <code className="rounded bg-slate-950 px-1 py-0.5 font-mono text-[11px]">.env</code> and restart the backend.
                  </p>
                </div>
              )}

              {onRetryConnection && (
                <button
                  type="button"
                  onClick={onRetryConnection}
                  className="mt-3 inline-flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-900 px-3 py-1.5 text-xs font-medium text-slate-200 transition hover:bg-slate-800"
                >
                  <RefreshCw className="h-3.5 w-3.5" /> Retry connection
                </button>
              )}
            </>
          )}

          {error && (
            <div className="mt-4 w-full rounded-lg border border-rose-500/35 bg-rose-950/35 px-3 py-2 text-xs text-rose-200">
              {error}
            </div>
          )}
        </div>

        <p className="mt-7 border-t border-slate-800/80 pt-5 text-center text-[11px] leading-relaxed text-slate-500">
          OAuth 2.0 RS256 verification · Local-first privacy · Policy-gated tools
        </p>
      </div>
    </div>
  );
}
