import { render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { SignalGauge } from '@/components/SignalGauge';

describe('SignalGauge', () => {
  it('renders bars, the numeric FIC and a secondary rssi from a signal', () => {
    render(<SignalGauge signal={{ fic: 63, rssi: 50, valid: true }} />);
    const gauge = screen.getByTestId('signal-gauge');
    expect(gauge).toHaveTextContent('FIC 63');
    expect(gauge).toHaveTextContent('rssi 50');
    expect(gauge.querySelector('.signal-bars')).not.toBeNull();
  });

  it('renders the muted empty state when there is no signal', () => {
    render(<SignalGauge signal={null} />);
    const gauge = screen.getByTestId('signal-gauge');
    expect(gauge).toHaveTextContent('no signal');
    expect(gauge.querySelector('.signal-bars')).toBeNull();
  });

  it('shows the muted state for an invalid mux (valid false, FIC 0)', () => {
    render(<SignalGauge signal={{ fic: 0, rssi: 51, valid: false }} />);
    expect(screen.getByTestId('signal-gauge')).toHaveTextContent('no signal');
  });
});
