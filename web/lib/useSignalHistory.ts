import { useEffect, useRef, useState } from 'react';
import type { Quality } from '@/lib/types';

const REPEAT_MS = 3000;

/**
 * Rolling window of the live FIC values. Every SSE snapshot (volume changes
 * too) brings a new `signal` object, so a value is appended only when the FIC
 * changed or 3 s have passed since the last append. Starts over when the
 * station changes.
 */
export function useSignalHistory(
  signal: Quality | null,
  stationId: number | null,
  max = 20,
): number[] {
  const [history, setHistory] = useState<number[]>([]);
  const lastStation = useRef(stationId);
  const lastAppend = useRef<{ fic: number; at: number } | null>(null);

  useEffect(() => {
    if (lastStation.current !== stationId) {
      // The signal still belongs to the previous station: drop it, start fresh.
      lastStation.current = stationId;
      lastAppend.current = null;
      setHistory([]);
      return;
    }
    if (signal === null) return;
    const now = Date.now();
    const last = lastAppend.current;
    if (last && last.fic === signal.fic && now - last.at < REPEAT_MS) return;
    lastAppend.current = { fic: signal.fic, at: now };
    setHistory((prev) => [...prev, signal.fic].slice(-max));
  }, [signal, stationId, max]);

  return history;
}
