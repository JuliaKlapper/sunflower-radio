import { render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { SignalReadout } from '@/components/SignalReadout';

describe('SignalReadout', () => {
  it('shows a short SIG label over the FIC, text only, named in full', () => {
    const { container } = render(<SignalReadout signal={{ fic: 86, rssi: 50, valid: true }} />);
    const gauge = screen.getByTestId('signal-gauge');
    expect(gauge).toHaveTextContent('SIG86');
    expect(gauge).toHaveAttribute('aria-label', 'Signal 86');
    expect(container.querySelector('svg')).toBeNull();
  });

  it('puts rssi in the title', () => {
    render(<SignalReadout signal={{ fic: 86, rssi: 50, valid: true }} />);
    expect(screen.getByTestId('signal-gauge')).toHaveAttribute(
      'title',
      expect.stringContaining('50'),
    );
  });

  it('shows a dash for null and for an invalid zero mux, named "no signal"', () => {
    const { rerender } = render(<SignalReadout signal={null} />);
    const gauge = () => screen.getByTestId('signal-gauge');
    expect(gauge()).toHaveTextContent('SIG–');
    expect(gauge()).toHaveAttribute('aria-label', 'No signal');
    rerender(<SignalReadout signal={{ fic: 0, rssi: 1, valid: false }} />);
    expect(gauge()).toHaveAttribute('aria-label', 'No signal');
  });
});
