import { fireEvent, render, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { StationList } from '@/components/StationList';
import type { Station } from '@/lib/types';

const STATIONS: Station[] = [
  { id: 0, name: 'BR Klassik', quality: { fic: 100, rssi: 55, valid: true } },
  { id: 1, name: 'Bayern 3', quality: { fic: 63, rssi: 50, valid: true } },
  { id: 2, name: 'egoFM', quality: { fic: 42, rssi: 48, valid: true } },
];

describe('StationList', () => {
  it('renders every station name, in positional order', () => {
    render(<StationList stations={STATIONS} selectedId={0} onSelect={vi.fn()} />);
    const rows = screen.getAllByTestId(/station-row-\d+/);
    expect(rows.map((r) => r.textContent)).toEqual([
      expect.stringContaining('BR Klassik'),
      expect.stringContaining('Bayern 3'),
      expect.stringContaining('egoFM'),
    ]);
  });

  it('shows the numeric FIC and a secondary rssi readout', () => {
    render(<StationList stations={STATIONS} selectedId={0} onSelect={vi.fn()} />);
    const row = screen.getByTestId('station-row-0');
    expect(row).toHaveTextContent('100');
    expect(row).toHaveTextContent('rssi 55');
  });

  it('greys a low-FIC row as weak while keeping the name legible', () => {
    render(<StationList stations={STATIONS} selectedId={0} onSelect={vi.fn()} />);
    const weakRow = screen.getByTestId('station-row-2');
    expect(weakRow.className).toContain('station-row-weak');
    expect(weakRow).toHaveTextContent('egoFM');
  });

  it('highlights the selected row', () => {
    render(<StationList stations={STATIONS} selectedId={1} onSelect={vi.fn()} />);
    expect(screen.getByTestId('station-row-1').className).toContain('station-row-selected');
    expect(screen.getByTestId('station-row-0').className).not.toContain('station-row-selected');
  });

  it('clicking a row selects that station id', () => {
    const onSelect = vi.fn();
    render(<StationList stations={STATIONS} selectedId={0} onSelect={onSelect} />);
    fireEvent.click(screen.getByTestId('station-row-2'));
    expect(onSelect).toHaveBeenCalledWith(2);
  });

  it('degrades gracefully when quality is missing', () => {
    const noQuality: Station[] = [{ id: 0, name: 'Unknown Signal' }];
    render(<StationList stations={noQuality} selectedId={null} onSelect={vi.fn()} />);
    expect(screen.getByTestId('station-row-0')).toHaveTextContent('Unknown Signal');
  });

  it('disables every row while scanning', () => {
    render(<StationList stations={STATIONS} selectedId={0} onSelect={vi.fn()} disabled />);
    expect(screen.getByTestId('station-row-1')).toBeDisabled();
  });
});
