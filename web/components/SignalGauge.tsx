'use client';

import type { Quality } from '@/lib/types';
import { SignalBars } from './SignalBars';

interface SignalGaugeProps {
  signal: Quality | null;
}

/**
 * Live reception gauge for the currently-tuned station: reuses the shared
 * <SignalBars> (FIC 0-100 → 5 bars) with the numeric FIC and a small secondary
 * `rssi` readout. Shows a muted "no signal" when there is no live read yet or the
 * mux is invalid — rssi alone is misleading, so FIC/valid drive the state.
 */
export function SignalGauge({ signal }: SignalGaugeProps) {
  if (signal === null || (!signal.valid && signal.fic === 0)) {
    return (
      <div className="signal-gauge signal-gauge-empty" data-testid="signal-gauge">
        <span className="signal-gauge-muted">no signal</span>
      </div>
    );
  }

  return (
    <div className="signal-gauge" data-testid="signal-gauge">
      <SignalBars fic={signal.fic} />
      <span className="signal-gauge-fic">FIC {signal.fic}</span>
      <span className="signal-gauge-rssi">· rssi {signal.rssi}</span>
    </div>
  );
}
