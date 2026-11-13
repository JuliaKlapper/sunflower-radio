import { render, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { EarlierList } from '@/components/EarlierList';

describe('EarlierList', () => {
  it('renders local HH:MM and the text, with the station name in the heading', () => {
    const at = new Date(2026, 10, 13, 14, 5).toISOString();
    render(<EarlierList stationName="Bayern 2" entries={[{ text: 'Song A', at }]} />);
    const list = screen.getByTestId('earlier');
    expect(list).toHaveTextContent('Earlier on Bayern 2');
    expect(list).toHaveTextContent('14:05');
    expect(list).toHaveTextContent('Song A');
  });

  it('leaves out the text the now-playing card is showing', () => {
    const at = new Date(2026, 10, 13, 15, 0).toISOString();
    render(
      <EarlierList
        stationName="MEGA 80's"
        entries={[
          { text: 'A Glass Of Champagne - Sailor', at },
          { text: 'Older Song', at },
        ]}
        onCard="A Glass Of Champagne - Sailor"
      />,
    );
    expect(screen.queryByText('A Glass Of Champagne - Sailor')).toBeNull();
    expect(screen.getByText('Older Song')).toBeInTheDocument();
  });

  it('renders nothing for no entries', () => {
    render(<EarlierList stationName="Bayern 2" entries={[]} />);
    expect(screen.queryByTestId('earlier')).toBeNull();
  });

  it('skips entries with an invalid date', () => {
    render(<EarlierList stationName="X" entries={[{ text: 'Bad', at: 'nope' }]} />);
    expect(screen.queryByText('Bad')).toBeNull();
  });

  it('renders identical entries without a duplicate-key warning', () => {
    const error = vi.spyOn(console, 'error').mockImplementation(() => {});
    const at = new Date(2026, 10, 13, 14, 5).toISOString();
    render(
      <EarlierList
        stationName="X"
        entries={[
          { text: 'Same', at },
          { text: 'Same', at },
        ]}
      />,
    );
    expect(screen.getAllByText('Same')).toHaveLength(2);
    expect(error).not.toHaveBeenCalled();
    error.mockRestore();
  });
});
