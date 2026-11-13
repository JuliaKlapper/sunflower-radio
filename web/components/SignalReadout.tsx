import type { Quality } from '@/lib/types';

interface SignalReadoutProps {
  signal: Quality | null;
}

/** Live reception readout: the current FIC number as plain text. */
export function SignalReadout({ signal }: SignalReadoutProps) {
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
    </div>
  );
}
