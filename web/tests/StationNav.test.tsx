import { fireEvent, render, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { StationNav } from '@/components/StationNav';
import type { Station } from '@/lib/types';

const STATIONS: Station[] = [
  { id: 0, name: 'Alpha' },
  { id: 1, name: 'Bravo' },
  { id: 2, name: 'Charlie' },
];

describe('StationNav', () => {
  it('steps next to the following station id', () => {
    const onSelect = vi.fn();
    render(<StationNav stations={STATIONS} selectedId={0} onSelect={onSelect} />);
    expect(screen.getByTestId('station-position')).toHaveTextContent('00 / 03');
    fireEvent.click(screen.getByLabelText('Next station'));
    expect(onSelect).toHaveBeenCalledWith(1);
  });

  it('wraps from the first station to the last on previous', () => {
    const onSelect = vi.fn();
    render(<StationNav stations={STATIONS} selectedId={0} onSelect={onSelect} />);
    fireEvent.click(screen.getByLabelText('Previous station'));
    expect(onSelect).toHaveBeenCalledWith(2);
  });

  it('wraps from the last station to the first on next', () => {
    const onSelect = vi.fn();
    render(<StationNav stations={STATIONS} selectedId={2} onSelect={onSelect} />);
    expect(screen.getByTestId('station-position')).toHaveTextContent('02 / 03');
    fireEvent.click(screen.getByLabelText('Next station'));
    expect(onSelect).toHaveBeenCalledWith(0);
  });

  it('shows the selected station number, as on the dial', () => {
    render(<StationNav stations={STATIONS} selectedId={1} onSelect={vi.fn()} />);
    expect(screen.getByTestId('station-position')).toHaveTextContent('01 / 03');
  });

  it('a missing selection shows "— / N"', () => {
    render(<StationNav stations={STATIONS} selectedId={99} onSelect={vi.fn()} />);
    expect(screen.getByTestId('station-position')).toHaveTextContent('— / 03');
  });

  it('0 stations: both buttons disabled, readout "— / 0"', () => {
    const onSelect = vi.fn();
    render(<StationNav stations={[]} selectedId={null} onSelect={onSelect} />);
    expect(screen.getByLabelText('Next station')).toBeDisabled();
    expect(screen.getByLabelText('Previous station')).toBeDisabled();
    expect(screen.getByTestId('station-position')).toHaveTextContent('— / 0');
  });

  it('1 station: next re-selects that station', () => {
    const onSelect = vi.fn();
    render(<StationNav stations={[STATIONS[0]]} selectedId={0} onSelect={onSelect} />);
    expect(screen.getByTestId('station-position')).toHaveTextContent('00 / 01');
    fireEvent.click(screen.getByLabelText('Next station'));
    expect(onSelect).toHaveBeenCalledWith(0);
  });
});
