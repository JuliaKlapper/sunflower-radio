'use client';

import { useCallback, useEffect, useState, type CSSProperties } from 'react';
import { ApiRequestError, getStations, scan, setStation, setVolume } from '@/lib/api';
import { useStateStream } from '@/lib/useStateStream';
import { useNowPlaying } from '@/lib/useNowPlaying';
import type { Station } from '@/lib/types';
import { stationHue } from '@/lib/colors';
import { PetalDial } from '@/components/PetalDial';
import { StationNav } from '@/components/StationNav';
import { NowPlayingCard } from '@/components/NowPlayingCard';
import { VolumeSlider } from '@/components/VolumeSlider';
import { ScanningOverlay } from '@/components/ScanningOverlay';
import { StationList } from '@/components/StationList';
import { SignalReadout } from '@/components/SignalReadout';
import { EarlierList } from '@/components/EarlierList';
import { ThemeToggle } from '@/components/ThemeToggle';

const DEFAULT_HUE = 330;

// The single-screen sunflower control panel. The SSE stream is the one
// source of truth for the live state; the station *list* is fetched on each stream
// (re)connect and after a rescan (it isn't carried on the state snapshot). Every control
// commits through the typed api client and converges back via the stream.
export default function Home() {
  const { state, connected } = useStateStream();
  const [stations, setStations] = useState<Station[]>([]);
  const [scanning, setScanning] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Load the list on every stream (re)connect, not only on mount: a load that
  // failed while the Pi restarted would otherwise never retry.
  useEffect(() => {
    if (!connected) return;
    getStations()
      .then(setStations)
      .catch(() => {
        // best-effort; the next reconnect retries, the stream still drives state
      });
  }, [connected]);

  const selectedId = state?.station?.id ?? null;
  const volume = state?.volume ?? 0;
  const selectedIndex = stations.findIndex((s) => s.id === selectedId);
  const colorIndex = Math.max(selectedIndex, 0);
  // No stations or no selection yet: the default pink, not hue 0 (red).
  const hue = selectedIndex >= 0 ? stationHue(selectedIndex, stations.length) : DEFAULT_HUE;
  const nowPlaying = useNowPlaying(state?.stationText ?? null, selectedId);

  const report = (err: unknown) => {
    setError(err instanceof ApiRequestError ? err.message : 'Request failed');
  };

  const handleSelect = useCallback((id: number) => {
    setError(null);
    setStation(id).catch(report);
  }, []);

  const handleVolume = useCallback((value: number) => {
    setError(null);
    setVolume(value).catch(report);
  }, []);

  const handleScan = useCallback(async () => {
    setScanning(true);
    setError(null);
    try {
      await scan();
      // The list changed: reload it, then the scan echo / SSE reconciles the
      // selection by identity back into the new list.
      setStations(await getStations());
    } catch (err) {
      report(err);
    } finally {
      setScanning(false);
    }
  }, []);

  return (
    <main className="app" style={{ '--station-hue': hue } as CSSProperties}>
      <div className="layout">
        <section className="player">
          <header className="app-header">
            <h1 className="wordmark">Sunflower</h1>
            <div className="app-header-end">
              <span
                className={`status ${connected ? 'status-on' : 'status-off'}`}
                data-testid="connection"
              >
                {connected ? 'live' : 'connecting…'}
              </span>
              <ThemeToggle />
            </div>
          </header>

          {state?.advisory ? (
            <p className="notice advisory" data-testid="advisory">
              {state.advisory}
            </p>
          ) : null}
          {error ? (
            <p className="notice error" data-testid="error">
              {error}
            </p>
          ) : null}

          <div className="dial-row">
            <SignalReadout signal={state?.signal ?? null} />
            <PetalDial
              stations={stations}
              selectedId={selectedId}
              onSelect={handleSelect}
              disabled={scanning}
            />
            <VolumeSlider volume={volume} onCommit={handleVolume} disabled={scanning} />
          </div>

          <StationNav
            stations={stations}
            selectedId={selectedId}
            onSelect={handleSelect}
            disabled={scanning}
          />

          <NowPlayingCard
            display={nowPlaying}
            stationName={state?.station?.name ?? ''}
            stationIndex={colorIndex}
            stationCount={stations.length}
          />

          <EarlierList
            stationName={state?.station?.name ?? ''}
            entries={state?.recentTexts ?? []}
            onCard={nowPlaying?.text ?? null}
          />
        </section>

        <section className="stations">
          <StationList
            stations={stations}
            selectedId={selectedId}
            onSelect={handleSelect}
            disabled={scanning}
            nowPlaying={state?.stationText ?? null}
            onScan={handleScan}
            scanning={scanning}
          />
        </section>
      </div>

      <ScanningOverlay visible={scanning} />
    </main>
  );
}
