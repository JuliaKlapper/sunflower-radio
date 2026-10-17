'use client';

import type { Station } from '@/lib/types';
import { SignalBars } from './SignalBars';

interface StationListProps {
  stations: Station[];
  selectedId: number | null;
  // Tapping a row tunes that station immediately.
  onSelect: (id: number) => void;
  disabled?: boolean;
}

// Scan-time `valid` is always true (invalid ensembles are excluded upstream),
// so FIC alone discriminates a marginal reception from a strong one.
const WEAK_FIC_THRESHOLD = 50;

/**
 * Scrollable station list annotated with scan-time signal quality.
 * Every name stays fully legible and in positional order — no sorting, no
 * hiding, no auto-skip of weak stations (a deliberate non-goal).
 */
export function StationList({
  stations,
  selectedId,
  onSelect,
  disabled = false,
}: StationListProps) {
  return (
    <div className="station-list" data-testid="station-list">
      {stations.map((station) => {
        const isSelected = station.id === selectedId;
        const isWeak = (station.quality?.fic ?? 0) < WEAK_FIC_THRESHOLD;

        return (
          <button
            key={station.id}
            type="button"
            className={`station-row${isWeak ? ' station-row-weak' : ''}${
              isSelected ? ' station-row-selected' : ''
            }`}
            data-testid={`station-row-${station.id}`}
            aria-pressed={isSelected}
            disabled={disabled}
            onClick={() => onSelect(station.id)}
          >
            <span className="station-row-id">#{String(station.id).padStart(2, '0')}</span>
            <span className="station-row-name">{station.name}</span>
            {station.quality ? (
              <span className="station-row-quality">
                <SignalBars fic={station.quality.fic} />
                <span className="station-row-fic">{station.quality.fic}</span>
                <span className="station-row-rssi">rssi {station.quality.rssi}</span>
              </span>
            ) : null}
          </button>
        );
      })}
    </div>
  );
}
