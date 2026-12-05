'use client';

import { useEffect, useState } from 'react';
import type { RadioState, Station, UiVersion } from './types';

const BASE = process.env.NEXT_PUBLIC_API_BASE_URL ?? '';

export interface StateStream {
  // Latest server-authoritative state, or null until the first event arrives.
  state: RadioState | null;
  // The station list, sent on connect and again after every scan; empty until then.
  stations: Station[];
  connected: boolean;
  // The UI build the Pi serves right now (sent on connect), null until then or when
  // the Pi serves no versioned build.
  served: UiVersion | null;
}

/**
 * Subscribe to the server-authoritative SSE stream (`GET /api/events`).
 *
 * The server sends the station list and the current state immediately on connect,
 * the list again after every scan, and the state on every mutation from any
 * surface (knob or another client), so this hook is the single source of truth
 * the UI reconciles against. Native `EventSource` reconnects automatically on a
 * dropped stream; each (re)connect replays the list and the state, making the
 * client lossless across disconnects.
 *
 * The stream is closed while the tab is hidden and reopened when it is visible
 * again: browsers allow only ~6 HTTP/1.1 connections per host, and every open
 * stream holds one, so background tabs would otherwise starve a new tab's stream
 * and its commands.
 */
export function useStateStream(): StateStream {
  const [state, setState] = useState<RadioState | null>(null);
  const [stations, setStations] = useState<Station[]>([]);
  const [connected, setConnected] = useState(false);
  const [served, setServed] = useState<UiVersion | null>(null);

  useEffect(() => {
    let source: EventSource | null = null;

    const open = () => {
      source = new EventSource(`${BASE}/api/events`);
      source.addEventListener('open', () => setConnected(true));
      source.addEventListener('error', () => setConnected(false));
      source.addEventListener('version', (event) => {
        const served = JSON.parse((event as MessageEvent).data) as Partial<UiVersion>;
        // Without a build id there is nothing to compare: never a stale warning.
        if (typeof served.build === 'string' && served.build) {
          setServed({ build: served.build, version: served.version ?? '' });
        }
      });
      source.addEventListener('stations', (event) => {
        setStations(JSON.parse((event as MessageEvent).data) as Station[]);
      });
      source.addEventListener('state', (event) => {
        setState(JSON.parse((event as MessageEvent).data) as RadioState);
      });
    };

    const close = () => {
      source?.close();
      source = null;
      setConnected(false);
    };

    const onVisibilityChange = () => {
      if (document.visibilityState === 'hidden') close();
      else if (source === null) open();
    };

    if (document.visibilityState !== 'hidden') open();
    document.addEventListener('visibilitychange', onVisibilityChange);
    return () => {
      document.removeEventListener('visibilitychange', onVisibilityChange);
      source?.close();
    };
  }, []);

  return { state, stations, connected, served };
}
