'use client';

import type { Station } from '@/lib/types';
import { stationNumber } from '@/lib/stationNumber';

interface StationNavProps {
  stations: Station[];
  selectedId: number | null;
  // Stepping tunes the neighbour immediately — reliable on a dense dial.
  onSelect: (id: number) => void;
  disabled?: boolean;
}

const pad = (n: number) => String(n).padStart(2, '0');

function Chevron({ direction }: { direction: 'left' | 'right' }) {
  return (
    <svg width="16" height="16" viewBox="0 0 16 16" aria-hidden="true">
      <path
        d={direction === 'left' ? 'M10 3 L5 8 L10 13' : 'M6 3 L11 8 L6 13'}
        fill="none"
        stroke="currentColor"
        strokeWidth="2"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  );
}

/**
 * Back/next buttons with an `NN / total` position readout. Wraps at both ends
 * client-side (the backend 404s an out-of-range id; the wire id is the
 * positional index, so `(index + dir) mod n` is the neighbouring station's id).
 */
export function StationNav({ stations, selectedId, onSelect, disabled = false }: StationNavProps) {
  const count = stations.length;
  const index = stations.findIndex((s) => s.id === selectedId);

  const step = (direction: 1 | -1) => {
    if (count === 0) return;
    const base = index < 0 ? 0 : index;
    const next = (base + direction + count) % count;
    onSelect(stations[next].id);
  };

  const stepDisabled = disabled || count === 0;

  return (
    <div className="station-nav">
      <button
        type="button"
        className="station-nav-btn"
        aria-label="Previous station"
        disabled={stepDisabled}
        onClick={() => step(-1)}
      >
        <Chevron direction="left" />
      </button>
      <span className="station-position" data-testid="station-position">
        {index >= 0 ? stationNumber(stations[index].id) : '—'} / {count === 0 ? '0' : pad(count)}
      </span>
      <button
        type="button"
        className="station-nav-btn"
        aria-label="Next station"
        disabled={stepDisabled}
        onClick={() => step(1)}
      >
        <Chevron direction="right" />
      </button>
    </div>
  );
}
