import { render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { SignalReadout } from '@/components/SignalReadout';

describe('SignalReadout', () => {
  it('shows the FIC as text only, with no line', () => {
    const { container } = render(<SignalReadout signal={{ fic: 86, rssi: 50, valid: true }} />);
    expect(screen.getByTestId('signal-gauge')).toHaveTextContent('Signal 86');
    expect(container.querySelector('svg')).toBeNull();
  });

  it('puts rssi in the title', () => {
    render(<SignalReadout signal={{ fic: 86, rssi: 50, valid: true }} />);
    expect(screen.getByTestId('signal-gauge')).toHaveAttribute(
      'title',
      expect.stringContaining('50'),
    );
  });

  it('shows "no signal" for null and for an invalid zero mux', () => {
    const { rerender } = render(<SignalReadout signal={null} />);
    expect(screen.getByTestId('signal-gauge')).toHaveTextContent('no signal');
    rerender(<SignalReadout signal={{ fic: 0, rssi: 1, valid: false }} />);
    expect(screen.getByTestId('signal-gauge')).toHaveTextContent('no signal');
  });
});
