import { useEffect, useRef } from 'react';
import type { AssistantState } from '../types';

interface JohnCoreProps {
  state: AssistantState;
  size?: number;
}

const STATE_META: Record<AssistantState, { accent: string; soft: string; label: string }> = {
  idle: { accent: '#38bdf8', soft: 'rgba(56, 189, 248, 0.22)', label: 'Ready' },
  listening: { accent: '#22d3ee', soft: 'rgba(34, 211, 238, 0.34)', label: 'Listening' },
  thinking: { accent: '#60a5fa', soft: 'rgba(96, 165, 250, 0.36)', label: 'Thinking' },
  speaking: { accent: '#34d399', soft: 'rgba(52, 211, 153, 0.32)', label: 'Speaking' },
  error: { accent: '#fb7185', soft: 'rgba(251, 113, 133, 0.32)', label: 'Attention' },
};

export function JohnCore({ state, size = 180 }: JohnCoreProps) {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const meta = STATE_META[state];

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext('2d');
    if (!ctx) return;

    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    canvas.width = size * dpr;
    canvas.height = size * dpr;
    ctx.scale(dpr, dpr);

    let rafId = 0;
    let t = 0;

    const draw = () => {
      const speed =
        state === 'thinking' ? 0.032 : state === 'listening' || state === 'speaking' ? 0.026 : 0.012;
      t += speed;

      const cx = size / 2;
      const cy = size / 2;
      ctx.clearRect(0, 0, size, size);

      const breathe =
        state === 'listening' || state === 'speaking'
          ? 1 + Math.sin(t * 4.5) * 0.055
          : 1 + Math.sin(t * 1.8) * 0.025;

      // Soft ambient halo
      const halo = ctx.createRadialGradient(cx, cy, size * 0.06, cx, cy, size * 0.46);
      halo.addColorStop(0, meta.soft);
      halo.addColorStop(0.55, 'rgba(14, 165, 233, 0.05)');
      halo.addColorStop(1, 'rgba(9, 13, 20, 0)');
      ctx.fillStyle = halo;
      ctx.beginPath();
      ctx.arc(cx, cy, size * 0.46, 0, Math.PI * 2);
      ctx.fill();

      // Hairline outer orbital ring
      ctx.save();
      ctx.translate(cx, cy);
      ctx.rotate(t * 0.35);
      ctx.strokeStyle = meta.accent;
      ctx.lineWidth = 1.25;
      ctx.globalAlpha = 0.28;
      ctx.beginPath();
      ctx.arc(0, 0, size * 0.38, 0, Math.PI * 2);
      ctx.stroke();

      // Subtle traveling arc highlight
      ctx.globalAlpha = 0.85;
      ctx.lineWidth = 2;
      ctx.lineCap = 'round';
      ctx.beginPath();
      ctx.arc(0, 0, size * 0.38, 0, Math.PI * 0.45);
      ctx.stroke();
      ctx.restore();

      // Inner crisp ring
      ctx.save();
      ctx.translate(cx, cy);
      ctx.rotate(-t * 0.5);
      ctx.strokeStyle = meta.accent;
      ctx.lineWidth = 1.2;
      ctx.globalAlpha = 0.35;
      ctx.beginPath();
      ctx.arc(0, 0, size * 0.28 * breathe, 0, Math.PI * 2);
      ctx.stroke();
      ctx.restore();

      // Calm luminous nucleus
      const coreR = size * 0.19 * breathe;
      const core = ctx.createRadialGradient(
        cx - coreR * 0.25,
        cy - coreR * 0.25,
        coreR * 0.08,
        cx,
        cy,
        coreR
      );
      core.addColorStop(0, '#f0f9ff');
      core.addColorStop(0.45, meta.accent);
      core.addColorStop(1, 'rgba(14, 165, 233, 0.16)');
      ctx.fillStyle = core;
      ctx.beginPath();
      ctx.arc(cx, cy, coreR, 0, Math.PI * 2);
      ctx.fill();

      rafId = requestAnimationFrame(draw);
    };

    rafId = requestAnimationFrame(draw);
    return () => cancelAnimationFrame(rafId);
  }, [size, state, meta.accent, meta.soft]);

  return (
    <div className="relative flex flex-col items-center justify-center select-none">
      <canvas ref={canvasRef} style={{ width: size, height: size }} />
      <div className="mt-1 inline-flex items-center gap-1.5 rounded-full border border-slate-700/70 bg-slate-900/70 px-2.5 py-0.5 text-[11px] font-medium text-slate-300">
        <span
          className={`h-1.5 w-1.5 rounded-full ${state !== 'idle' ? 'animate-pulse' : ''}`}
          style={{ backgroundColor: meta.accent }}
        />
        {meta.label}
      </div>
    </div>
  );
}
