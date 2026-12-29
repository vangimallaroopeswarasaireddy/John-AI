import { motion } from 'framer-motion';
import type { AssistantState } from '../types';

export function Waveform({ state }: { state: AssistantState }) {
  const active = state === 'listening' || state === 'speaking' || state === 'thinking';
  const bars = Array.from({ length: 18 }, (_, i) => i);

  return (
    <div className="flex h-7 items-center justify-center gap-1" aria-hidden="true">
      {bars.map((i) => {
        const peak =
          state === 'speaking'
            ? 20 + (i % 4) * 4
            : state === 'listening'
            ? 16 + (i % 3) * 5
            : state === 'thinking'
            ? 12 + (i % 2) * 4
            : 4;
        return (
          <motion.span
            key={i}
            className="w-0.5 rounded-full bg-sky-400"
            animate={{
              height: active ? [4, peak, 6, Math.max(5, peak * 0.6), 4] : 4,
              opacity: active ? 0.9 : 0.25,
            }}
            transition={{
              duration: active ? 0.8 + (i % 5) * 0.14 : 0.4,
              repeat: active ? Infinity : 0,
              ease: 'easeInOut',
              delay: i * 0.04,
            }}
          />
        );
      })}
    </div>
  );
}
