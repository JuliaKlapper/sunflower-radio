import type { Quality } from '@/lib/types';

const WIDTH = 150;
const HEIGHT = 22;

interface SignalSparklineProps {
  signal: Quality | null;
  history: number[];
}

function toPoints(history: number[]): string {
  const min = Math.min(...history);
  const max = Math.max(...history);
  const range = max - min;
  return history
    .map((value, i) => {
      const x = (i / (history.length - 1)) * WIDTH;
      const y = range === 0 ? HEIGHT / 2 : HEIGHT - ((value - min) / range) * HEIGHT;
      return `${x.toFixed(1)},${y.toFixed(1)}`;
    })
    .join(' ');
}

/** Live reception readout: FIC number plus a sparkline of the recent window. */
export function SignalSparkline({ signal, history }: SignalSparklineProps) {
  if (signal === null || (!signal.valid && signal.fic === 0)) {
    return (
      <div className="signal-gauge signal-gauge-empty" data-testid="signal-gauge">
        <span className="signal-gauge-muted">no signal</span>
      </div>
    );
  }

  return (
    <div className="signal-gauge" data-testid="signal-gauge" title={`rssi ${signal.rssi}`}>
      <span className="signal-gauge-label">Signal</span>{' '}
      <span className="signal-gauge-fic">{signal.fic}</span>
      {history.length >= 2 ? (
        <svg
          className="sparkline"
          width={WIDTH}
          height={HEIGHT}
          viewBox={`0 0 ${WIDTH} ${HEIGHT}`}
          aria-hidden
        >
          <polyline data-testid="sparkline" points={toPoints(history)} fill="none" />
        </svg>
      ) : null}
    </div>
  );
}
