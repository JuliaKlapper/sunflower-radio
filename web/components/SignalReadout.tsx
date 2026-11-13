import type { Quality } from '@/lib/types';

interface SignalReadoutProps {
  signal: Quality | null;
}

/**
 * Live reception readout left of the dial: a short "SIG" label over the FIC
 * number (a dash when there is no signal), mirroring the volume on the right.
 */
export function SignalReadout({ signal }: SignalReadoutProps) {
  const none = signal === null || (!signal.valid && signal.fic === 0);

  return (
    <div
      className="signal-gauge"
      data-testid="signal-gauge"
      role="img"
      aria-label={none ? 'No signal' : `Signal ${signal.fic}`}
      title={none ? 'no signal' : `rssi ${signal.rssi}`}
    >
      <span className="signal-gauge-label">SIG</span>
      <span className={none ? 'signal-gauge-muted' : 'signal-gauge-fic'}>
        {none ? '–' : signal.fic}
      </span>
    </div>
  );
}
