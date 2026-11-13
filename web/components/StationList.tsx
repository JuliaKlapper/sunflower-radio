'use client';

import type { CSSProperties } from 'react';
import type { Station } from '@/lib/types';
import { stationColor } from '@/lib/colors';
import { RescanButton } from './RescanButton';
import { stationNumber } from '@/lib/stationNumber';
import { SignalBars } from './SignalBars';

interface StationListProps {
  stations: Station[];
  selectedId: number | null;
  // Tapping a row tunes that station immediately.
  onSelect: (id: number) => void;
  disabled?: boolean;
  // Raw DLS text of the current station, shown on the selected row.
  nowPlaying?: string | null;
  onScan: () => void;
  scanning?: boolean;
}

// Scan-time `valid` is always true (invalid ensembles are excluded upstream),
// so FIC alone discriminates a marginal reception from a strong one.
const WEAK_FIC_THRESHOLD = 50;

/**
 * Station list annotated with scan-time signal quality, headed by the
 * station count and the Rescan button. Every name stays fully legible and in
 * positional order — no sorting, no hiding, no auto-skip of weak stations.
 */
export function StationList({
  stations,
  selectedId,
  onSelect,
  disabled = false,
  nowPlaying = null,
  onScan,
  scanning = false,
}: StationListProps) {
  const count = stations.length;

  return (
    <div className="station-list" data-testid="station-list">
      <div className="station-list-header">
        <h2 className="station-list-heading">Stations · {count}</h2>
        <RescanButton onScan={onScan} disabled={scanning} />
      </div>
      <div className="station-list-rows">
        {stations.map((station, i) => {
          const isSelected = station.id === selectedId;
          const isWeak = (station.quality?.fic ?? 0) < WEAK_FIC_THRESHOLD;
          const style = {
            '--row-color': stationColor(i, count),
            ...(isSelected
              ? {
                  '--row-tint': stationColor(i, count, 0.12),
                  '--row-border': stationColor(i, count, 0.35),
                }
              : {}),
          } as CSSProperties;

          return (
            <button
              key={station.id}
              type="button"
              className={`station-row${isWeak ? ' station-row-weak' : ''}${
                isSelected ? ' station-row-selected' : ''
              }`}
              style={style}
              data-testid={`station-row-${station.id}`}
              title={
                station.quality
                  ? `FIC ${station.quality.fic} · rssi ${station.quality.rssi}`
                  : undefined
              }
              aria-pressed={isSelected}
              disabled={disabled}
              onClick={() => onSelect(station.id)}
            >
              <svg
                className="station-row-petal"
                width="10"
                height="18"
                viewBox="-6 -18 12 18"
                aria-hidden="true"
              >
                <path d="M0,0 Q5,-8 0,-18 Q-5,-8 0,0Z" fill={stationColor(i, count)} />
              </svg>
              <span className="station-row-id">{stationNumber(station.id)}</span>
              <span className="station-row-text">
                <span className="station-row-name">{station.name}</span>
                {isSelected && nowPlaying ? (
                  <span className="station-row-now" data-testid="station-row-now">
                    {nowPlaying}
                  </span>
                ) : null}
              </span>
              {station.quality ? <SignalBars fic={station.quality.fic} /> : null}
            </button>
          );
        })}
      </div>
    </div>
  );
}
