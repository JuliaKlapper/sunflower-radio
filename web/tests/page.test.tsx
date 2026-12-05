import { fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import type { RadioState, Station, UiVersion } from '@/lib/types';

// Mock the api client and the SSE hook so the page test exercises orchestration
// (immediate-tune dispatch, scanning state) without real fetch/SSE.
const { api, streamRef } = vi.hoisted(() => ({
  api: {
    scan: vi.fn(),
    setStation: vi.fn(),
    setVolume: vi.fn(),
    ApiRequestError: class ApiRequestError extends Error {},
  },
  streamRef: {
    current: { state: null, stations: [], connected: false } as {
      state: RadioState | null;
      stations: Station[];
      connected: boolean;
      served?: UiVersion | null;
    },
  },
}));

vi.mock('@/lib/api', () => api);
vi.mock('@/lib/useStateStream', () => ({ useStateStream: () => streamRef.current }));
// The browser-side cover lookup is offline in tests: always "not found".
vi.mock('@/lib/lookup', () => ({ lookupTrack: vi.fn().mockResolvedValue(null) }));

import Home from '@/app/page';

const STATIONS = [
  { id: 0, name: 'Alpha', quality: { fic: 100, rssi: 55, valid: true } },
  { id: 1, name: 'Bravo', quality: { fic: 63, rssi: 50, valid: true } },
];

beforeEach(() => {
  vi.clearAllMocks();
  api.scan.mockResolvedValue({
    volume: 30,
    station: STATIONS[0],
    advisory: null,
    signal: null,
    stationText: null,
  });
  api.setStation.mockResolvedValue({
    volume: 30,
    station: STATIONS[1],
    advisory: null,
    signal: null,
    stationText: null,
  });
  streamRef.current = { state: null, stations: [], connected: false, served: null };
});

afterEach(() => {
  vi.unstubAllEnvs();
});

describe('Home', () => {
  it('renders the header and the pre-stream connecting status', async () => {
    render(<Home />);
    expect(await screen.findByText('Sunflower')).toBeInTheDocument();
    expect(document.body.textContent).not.toContain('🌻');
    expect(screen.getByTestId('connection')).toHaveTextContent('connecting');
  });

  it('sets --station-hue from the selected station', async () => {
    streamRef.current = {
      state: {
        volume: 30,
        station: { id: 1, name: 'Bravo' },
        advisory: null,
        signal: null,
        stationText: null,
      },
      stations: STATIONS,
      connected: true,
    };
    const { container } = render(<Home />);
    await screen.findByTestId('station-row-1');
    const main = container.querySelector('main') as HTMLElement;
    expect(main.style.getPropertyValue('--station-hue')).toBe('120');
  });

  it('falls back to a finite hue when the selection is not in the list', async () => {
    streamRef.current = {
      state: {
        volume: 30,
        station: { id: 99, name: 'Ghost' },
        advisory: null,
        signal: null,
        stationText: null,
      },
      stations: STATIONS,
      connected: true,
    };
    const { container } = render(<Home />);
    await screen.findByTestId('station-row-1');
    const main = container.querySelector('main') as HTMLElement;
    expect(main.style.getPropertyValue('--station-hue')).toBe('330');
  });

  it('uses the default pink hue before any stations load', () => {
    const { container } = render(<Home />);
    const main = container.querySelector('main') as HTMLElement;
    expect(main.style.getPropertyValue('--station-hue')).toBe('330');
  });

  it('shows the raw station text on the selected list row', async () => {
    streamRef.current = {
      state: {
        volume: 30,
        station: { id: 1, name: 'Bravo' },
        advisory: null,
        signal: null,
        stationText: 'Now playing: Artist - Title',
      },
      stations: STATIONS,
      connected: true,
    };
    render(<Home />);
    const row = await screen.findByTestId('station-row-1');
    expect(within(row).getByTestId('station-row-now')).toHaveTextContent(
      'Now playing: Artist - Title',
    );
  });

  it('shows the advisory in the player column, outside the station list', async () => {
    streamRef.current = {
      state: {
        volume: 30,
        station: null,
        advisory: 'No stations found',
        signal: null,
        stationText: null,
      },
      stations: STATIONS,
      connected: true,
    };
    const { container } = render(<Home />);
    const advisory = await screen.findByTestId('advisory');
    expect(advisory).toHaveTextContent('No stations found');
    expect(container.querySelector('.player')).toContainElement(advisory);
    expect(screen.getByTestId('station-list')).not.toContainElement(advisory);
  });

  it('renders the live station and volume from the stream', async () => {
    streamRef.current = {
      state: {
        volume: 62,
        station: { id: 1, name: 'Bravo' },
        advisory: null,
        signal: null,
        stationText: null,
      },
      stations: STATIONS,
      connected: true,
    };
    render(<Home />);
    expect(await screen.findByTestId('connection')).toHaveTextContent('live');
    expect(screen.getByTestId('sunflower-center')).toHaveTextContent('Bravo');
    expect(screen.getByTestId('volume-value')).toHaveTextContent('62%');
  });

  it('renders the station list alongside the dial and back/next nav', async () => {
    streamRef.current = {
      state: {
        volume: 30,
        station: { id: 0, name: 'Alpha' },
        advisory: null,
        signal: null,
        stationText: null,
      },
      stations: STATIONS,
      connected: true,
    };
    render(<Home />);
    expect(await screen.findByTestId('station-row-0')).toHaveTextContent('Alpha');
    expect(screen.getByTestId('station-list')).toBeInTheDocument();
    expect(screen.getByTestId('station-row-1')).toHaveTextContent('Bravo');
  });

  it('renders the live signal gauge and now-playing line from the stream', async () => {
    streamRef.current = {
      state: {
        volume: 30,
        station: { id: 0, name: 'Alpha' },
        advisory: null,
        signal: { fic: 63, rssi: 50, valid: true },
        stationText: 'The Weeknd – Blinding Lights',
      },
      stations: STATIONS,
      connected: true,
    };
    render(<Home />);
    expect(await screen.findByTestId('signal-gauge')).toHaveAttribute('aria-label', 'Signal 63');
    expect(await screen.findByTestId('now-playing')).toHaveTextContent('Blinding Lights');
  });

  it('shows "Earlier on Alpha" when recentTexts is present', async () => {
    streamRef.current = {
      state: {
        volume: 30,
        station: { id: 0, name: 'Alpha' },
        advisory: null,
        signal: null,
        stationText: 'Now',
        recentTexts: [{ text: 'Before', at: new Date(2026, 10, 13, 9, 7).toISOString() }],
      },
      stations: STATIONS,
      connected: true,
    };
    render(<Home />);
    const earlier = await screen.findByTestId('earlier');
    expect(earlier).toHaveTextContent('Earlier on Alpha');
    expect(earlier).toHaveTextContent('09:07');
  });

  it('hides the now-playing line when stationText is empty', async () => {
    streamRef.current = {
      state: {
        volume: 30,
        station: { id: 0, name: 'Alpha' },
        advisory: null,
        signal: null,
        stationText: null,
      },
      stations: STATIONS,
      connected: true,
    };
    render(<Home />);
    await screen.findByTestId('signal-gauge');
    expect(screen.queryByTestId('now-playing')).toBeNull();
  });

  it('tapping a dot dispatches an immediate tune', async () => {
    streamRef.current = {
      state: {
        volume: 30,
        station: { id: 0, name: 'Alpha' },
        advisory: null,
        signal: null,
        stationText: null,
      },
      stations: STATIONS,
      connected: true,
    };
    render(<Home />);
    fireEvent.click(await screen.findByTestId('dot-1'));
    expect(api.setStation).toHaveBeenCalledWith(1);
  });

  it('Rescan shows the overlay until the scan finishes; the new list comes from the stream', async () => {
    streamRef.current = { state: null, stations: STATIONS, connected: true };
    render(<Home />);
    await screen.findByTestId('dot-0');
    expect(screen.queryByTestId('scanning-overlay')).toBeNull();
    expect(document.querySelector('.panel-footer')).toBeNull();

    fireEvent.click(within(screen.getByTestId('station-list')).getByText(/Rescan/));
    expect(api.scan).toHaveBeenCalled();
    expect(screen.getByTestId('scanning-overlay')).toBeInTheDocument();
    await waitFor(() => expect(screen.queryByTestId('scanning-overlay')).toBeNull());
  });

  it('shows the running version in the footer and no notice when it matches the Pi', async () => {
    vi.stubEnv('NEXT_PUBLIC_BUILD_ID', 'lq3x9k');
    vi.stubEnv('NEXT_PUBLIC_VERSION', '1.0.0 · a1b2c3d');
    streamRef.current = {
      state: null,
      stations: STATIONS,
      connected: true,
      served: { build: 'lq3x9k', version: '1.0.0 · a1b2c3d' },
    };
    render(<Home />);
    expect(await screen.findByTestId('version')).toHaveTextContent('v1.0.0 · a1b2c3d');
    expect(screen.queryByTestId('update')).toBeNull();
  });

  it('warns when the Pi serves a newer build than this cached page', async () => {
    vi.stubEnv('NEXT_PUBLIC_BUILD_ID', 'lq3x9k');
    vi.stubEnv('NEXT_PUBLIC_VERSION', '1.0.0 · a1b2c3d');
    streamRef.current = {
      state: null,
      stations: STATIONS,
      connected: true,
      served: { build: 'lq4abc', version: '1.0.1 · b2c3d4e' },
    };
    render(<Home />);
    expect(await screen.findByTestId('update')).toHaveTextContent('A newer version');
    expect(screen.getByTestId('version')).toHaveTextContent('(old UI)');
  });
});
