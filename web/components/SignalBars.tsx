'use client';

const BAR_COUNT = 5;

interface SignalBarsProps {
  fic: number;
}

/**
 * Pure signal-strength indicator: maps FIC quality (0-100) onto 5 filled/empty
 * bars. Presentational only — reused by the station list (Phase 1) and the
 * live signal gauge (Phase 2).
 */
export function SignalBars({ fic }: SignalBarsProps) {
  const filled = Math.max(0, Math.min(BAR_COUNT, Math.round((fic / 100) * BAR_COUNT)));

  return (
    <span className="signal-bars" role="img" aria-label={`Signal quality ${fic}`}>
      {Array.from({ length: BAR_COUNT }, (_, i) => (
        <span
          key={i}
          className={`signal-bar${i < filled ? ' signal-bar-filled' : ''}`}
          aria-hidden="true"
        />
      ))}
    </span>
  );
}
