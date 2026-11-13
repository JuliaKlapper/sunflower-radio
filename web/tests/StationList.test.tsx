import { fireEvent, render, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { StationList } from '@/components/StationList';
import type { Station } from '@/lib/types';

const STATIONS: Station[] = [
  { id: 0, name: 'BR Klassik', quality: { fic: 100, rssi: 55, valid: true } },
  { id: 1, name: 'Bayern 3', quality: { fic: 63, rssi: 50, valid: true } },
  { id: 2, name: 'egoFM', quality: { fic: 42, rssi: 48, valid: true } },
];

const noop = () => {};

describe('StationList', () => {
  it('renders every station name, in positional order', () => {
    render(<StationList stations={STATIONS} selectedId={0} onSelect={vi.fn()} onScan={noop} />);
    const rows = screen.getAllByTestId(/^station-row-\d+$/);
    expect(rows.map((r) => r.textContent)).toEqual([
      expect.stringContaining('BR Klassik'),
      expect.stringContaining('Bayern 3'),
      expect.stringContaining('egoFM'),
    ]);
  });

  it('shows a header with the station count', () => {
    render(
      <StationList
        stations={STATIONS.slice(0, 2)}
        selectedId={0}
        onSelect={vi.fn()}
        onScan={noop}
      />,
    );
    expect(screen.getByText('Stations · 2')).toBeInTheDocument();
  });

  it('clicking Rescan in the header calls onScan', () => {
    const onScan = vi.fn();
    render(<StationList stations={STATIONS} selectedId={0} onSelect={vi.fn()} onScan={onScan} />);
    fireEvent.click(screen.getByText(/Rescan/));
    expect(onScan).toHaveBeenCalledTimes(1);
  });

  it('disables Rescan while scanning', () => {
    render(
      <StationList stations={STATIONS} selectedId={0} onSelect={vi.fn()} onScan={noop} scanning />,
    );
    expect(screen.getByText(/Rescan/).closest('button')).toBeDisabled();
  });

  it('shows a two-digit row number counting from 01, without a #', () => {
    render(<StationList stations={STATIONS} selectedId={0} onSelect={vi.fn()} onScan={noop} />);
    const row = screen.getByTestId('station-row-0');
    expect(row).toHaveTextContent('01');
    expect(row).not.toHaveTextContent('00');
    expect(row.textContent).not.toContain('#');
  });

  it('puts FIC and rssi in the row title', () => {
    render(<StationList stations={STATIONS} selectedId={0} onSelect={vi.fn()} onScan={noop} />);
    expect(screen.getByTestId('station-row-0')).toHaveAttribute('title', 'FIC 100 · rssi 55');
  });

  it('shows the now-playing text on the selected row only', () => {
    render(
      <StationList
        stations={STATIONS}
        selectedId={1}
        onSelect={vi.fn()}
        onScan={noop}
        nowPlaying="Billie Eilish - Birds of a Feather"
      />,
    );
    const nows = screen.getAllByTestId('station-row-now');
    expect(nows).toHaveLength(1);
    expect(screen.getByTestId('station-row-1')).toContainElement(nows[0]);
    expect(nows[0]).toHaveTextContent('Billie Eilish - Birds of a Feather');
  });

  it('omits the now-playing line when there is no text', () => {
    render(
      <StationList
        stations={STATIONS}
        selectedId={1}
        onSelect={vi.fn()}
        onScan={noop}
        nowPlaying={null}
      />,
    );
    expect(screen.queryByTestId('station-row-now')).toBeNull();
  });

  it('tints the selected row in its station colour', () => {
    render(<StationList stations={STATIONS} selectedId={1} onSelect={vi.fn()} onScan={noop} />);
    const row = screen.getByTestId('station-row-1');
    expect(row.style.getPropertyValue('--row-tint')).toBe('hsla(70, 90%, 60%, 0.12)');
    expect(row.style.getPropertyValue('--row-border')).toBe('hsla(70, 90%, 60%, 0.35)');
  });

  it('greys a low-FIC row as weak while keeping the name legible', () => {
    render(<StationList stations={STATIONS} selectedId={0} onSelect={vi.fn()} onScan={noop} />);
    const weakRow = screen.getByTestId('station-row-2');
    expect(weakRow.className).toContain('station-row-weak');
    expect(weakRow).toHaveTextContent('egoFM');
  });

  it('highlights the selected row', () => {
    render(<StationList stations={STATIONS} selectedId={1} onSelect={vi.fn()} onScan={noop} />);
    expect(screen.getByTestId('station-row-1').className).toContain('station-row-selected');
    expect(screen.getByTestId('station-row-1')).toHaveAttribute('aria-pressed', 'true');
    expect(screen.getByTestId('station-row-0').className).not.toContain('station-row-selected');
  });

  it('clicking a row selects that station id', () => {
    const onSelect = vi.fn();
    render(<StationList stations={STATIONS} selectedId={0} onSelect={onSelect} onScan={noop} />);
    fireEvent.click(screen.getByTestId('station-row-2'));
    expect(onSelect).toHaveBeenCalledWith(2);
  });

  it('degrades gracefully when quality is missing', () => {
    const noQuality: Station[] = [{ id: 0, name: 'Unknown Signal' }];
    render(<StationList stations={noQuality} selectedId={null} onSelect={vi.fn()} onScan={noop} />);
    expect(screen.getByTestId('station-row-0')).toHaveTextContent('Unknown Signal');
    expect(screen.getByTestId('station-row-0')).not.toHaveAttribute('title');
  });

  it('disables every row while scanning', () => {
    render(
      <StationList stations={STATIONS} selectedId={0} onSelect={vi.fn()} onScan={noop} disabled />,
    );
    expect(screen.getByTestId('station-row-1')).toBeDisabled();
  });
});
