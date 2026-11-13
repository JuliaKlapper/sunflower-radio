import { useEffect, useRef, useState } from 'react';
import type { Quality } from '@/lib/types';

/**
 * Rolling window of the live FIC values: appends one per new `signal` object
 * (each SSE snapshot) and starts over when the station changes.
 */
export function useSignalHistory(
  signal: Quality | null,
  stationId: number | null,
  max = 20,
): number[] {
  const [history, setHistory] = useState<number[]>([]);
  const lastStation = useRef(stationId);

  useEffect(() => {
    if (lastStation.current !== stationId) {
      // The signal still belongs to the previous station: drop it, start fresh.
      lastStation.current = stationId;
      setHistory([]);
      return;
    }
    if (signal === null) return;
    setHistory((prev) => [...prev, signal.fic].slice(-max));
  }, [signal, stationId, max]);

  return history;
}
