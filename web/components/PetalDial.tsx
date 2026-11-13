'use client';

import { useRef, useState, type CSSProperties } from 'react';
import type { Station } from '@/lib/types';
import { stationColor } from '@/lib/colors';
import { stationNumber } from '@/lib/stationNumber';

interface PetalDialProps {
  stations: Station[];
  selectedId: number | null;
  // Tapping a petal tunes that station immediately.
  onSelect: (id: number) => void;
  disabled?: boolean;
}

const DIAL = 264;
const CENTER = DIAL / 2;
const BASE_RADIUS = 92;
const PETAL_BOX_W = 24;
const PETAL_BOX_H = 56;
const NORMAL_LENGTH = 30;
const SELECTED_LENGTH = 44;
const SELECTED_HALF_WIDTH = 9;

function leafPath(w: number, h: number): string {
  return `M0,0 Q${w},${-h * 0.45} 0,${-h} Q${-w},${-h * 0.45} 0,0Z`;
}

/**
 * The petal dial: one petal per station around a ring that rotates so the
 * selection sits on top. The tooltip is a single unrotated element outside the
 * ring, so it never inherits the ring's or a petal's rotation.
 */
export function PetalDial({ stations, selectedId, onSelect, disabled = false }: PetalDialProps) {
  const count = stations.length;
  const selectedIndex = stations.findIndex((s) => s.id === selectedId);
  const selected = selectedIndex >= 0 ? stations[selectedIndex] : null;
  const step = count > 0 ? 360 / count : 0;

  // Keep the rotation continuous: move by the shortest signed delta so the ring
  // never spins almost a full turn. On a count change or missing selection, jump
  // to the turn of the target nearest the previous angle (no multi-turn spin).
  const prev = useRef<{ count: number; rotation: number } | null>(null);
  const target = selectedIndex < 0 ? 0 : -selectedIndex * step;
  let rotation = target;
  if (prev.current && selectedIndex >= 0 && prev.current.count === count) {
    const delta = ((((target - prev.current.rotation) % 360) + 540) % 360) - 180;
    rotation = prev.current.rotation + delta;
  } else if (prev.current) {
    rotation = target + 360 * Math.round((prev.current.rotation - target) / 360);
  }
  prev.current = { count, rotation };

  const [activeId, setActiveId] = useState<number | null>(null);
  const activeIndex = stations.findIndex((s) => s.id === activeId);
  // Drop a hover that is stale: the dial is disabled or the station is gone.
  if (activeId !== null && (disabled || activeIndex < 0)) setActiveId(null);
  const active = !disabled && activeIndex >= 0 ? stations[activeIndex] : null;

  let tooltipStyle: CSSProperties | undefined;
  if (active) {
    const angle = ((activeIndex * step + rotation) * Math.PI) / 180;
    const length = active.id === selectedId ? SELECTED_LENGTH : NORMAL_LENGTH;
    const r = BASE_RADIUS + length + 6;
    tooltipStyle = {
      left: CENTER + r * Math.sin(angle),
      top: CENTER - r * Math.cos(angle),
    };
  }

  const longName = selected !== null && selected.name.length > 10;

  return (
    <div className="dial" data-testid="sunflower">
      <div
        className="dial-ring"
        data-testid="dial-ring"
        style={{ transform: `rotate(${rotation}deg)` }}
      >
        {stations.map((station, index) => {
          const isSelected = station.id === selectedId;
          const length = isSelected ? SELECTED_LENGTH : NORMAL_LENGTH;
          const halfWidth = isSelected
            ? SELECTED_HALF_WIDTH
            : Math.min(5, (0.35 * 2 * Math.PI * BASE_RADIUS) / count);
          const color = stationColor(index, count);
          const style: CSSProperties = {
            transform: `rotate(${index * step}deg)`,
            opacity: isSelected ? 1 : 0.55,
          };
          return (
            <button
              key={station.id}
              type="button"
              className={`petal${isSelected ? ' petal-selected' : ''}`}
              data-testid={`dot-${station.id}`}
              aria-label={`Tune ${station.name}`}
              aria-pressed={isSelected}
              disabled={disabled}
              style={style}
              onClick={() => onSelect(station.id)}
              onPointerEnter={() => setActiveId(station.id)}
              onPointerLeave={() => setActiveId(null)}
              onFocus={() => setActiveId(station.id)}
              onBlur={() => setActiveId(null)}
            >
              <svg
                viewBox={`${-PETAL_BOX_W / 2} ${-PETAL_BOX_H} ${PETAL_BOX_W} ${PETAL_BOX_H}`}
                width={PETAL_BOX_W}
                height={PETAL_BOX_H}
                aria-hidden="true"
                style={isSelected ? { filter: `drop-shadow(0 0 6px ${color})` } : undefined}
              >
                <path
                  d={leafPath(halfWidth, length)}
                  fill={color}
                  stroke="transparent"
                  strokeWidth={6}
                  pointerEvents="all"
                />
              </svg>
            </button>
          );
        })}
      </div>

      {active ? (
        <div
          className="petal-tooltip"
          role="tooltip"
          data-testid="petal-tooltip"
          style={tooltipStyle}
        >
          {stationNumber(active.id)} {active.name}
        </div>
      ) : null}

      <div className="dial-center" data-testid="sunflower-center">
        {selected ? (
          <>
            <span className="dial-number">{stationNumber(selected.id)}</span>
            <span className={`dial-name${longName ? ' dial-name-long' : ''}`}>{selected.name}</span>
          </>
        ) : (
          <span className="dial-name dial-name-empty">—</span>
        )}
      </div>
    </div>
  );
}
