import { act, renderHook } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { useStateStream } from '@/lib/useStateStream';

// A stand-in for the browser's EventSource: records every instance so a test can
// play the server's side (open, named events) and check what the hook closed.
class FakeEventSource {
  static instances: FakeEventSource[] = [];
  readonly url: string;
  closed = false;
  private listeners = new Map<string, ((event: Event) => void)[]>();

  constructor(url: string) {
    this.url = url;
    FakeEventSource.instances.push(this);
  }

  addEventListener(type: string, listener: (event: Event) => void): void {
    this.listeners.set(type, [...(this.listeners.get(type) ?? []), listener]);
  }

  close(): void {
    this.closed = true;
  }

  emit(type: string, data?: unknown): void {
    const event =
      data === undefined ? new Event(type) : new MessageEvent(type, { data: JSON.stringify(data) });
    act(() => this.listeners.get(type)?.forEach((listener) => listener(event)));
  }
}

const STATE = {
  volume: 30,
  station: { id: 1, name: 'Bravo' },
  advisory: null,
  signal: null,
  stationText: null,
};
const STATIONS = [
  { id: 0, name: 'Alpha', quality: { fic: 100, rssi: 55, valid: true } },
  { id: 1, name: 'Bravo', quality: { fic: 63, rssi: 50, valid: true } },
];

let visibility: DocumentVisibilityState = 'visible';

function setVisibility(value: DocumentVisibilityState): void {
  visibility = value;
  act(() => {
    document.dispatchEvent(new Event('visibilitychange'));
  });
}

const latest = () => FakeEventSource.instances[FakeEventSource.instances.length - 1];

beforeEach(() => {
  FakeEventSource.instances = [];
  visibility = 'visible';
  vi.stubGlobal('EventSource', FakeEventSource);
  vi.spyOn(document, 'visibilityState', 'get').mockImplementation(() => visibility);
});

afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

describe('useStateStream', () => {
  it('takes the station list and the state from the stream', () => {
    const { result } = renderHook(() => useStateStream());
    expect(latest().url).toBe('/api/events');
    expect(result.current).toEqual({ state: null, stations: [], connected: false, served: null });

    latest().emit('open');
    latest().emit('stations', STATIONS);
    latest().emit('state', STATE);

    expect(result.current).toEqual({
      state: STATE,
      stations: STATIONS,
      connected: true,
      served: null,
    });
  });

  it('takes the build the Pi serves from the stream', () => {
    const { result } = renderHook(() => useStateStream());
    latest().emit('version', { build: 'lq3x9k', version: '1.0.0 · a1b2c3d' });
    expect(result.current.served).toEqual({ build: 'lq3x9k', version: '1.0.0 · a1b2c3d' });
  });

  it('ignores a version event without a build id', () => {
    const { result } = renderHook(() => useStateStream());
    latest().emit('version', { version: '1.0.0' });
    expect(result.current.served).toBeNull();
  });

  it('closes the stream while the tab is hidden and reopens it when visible', () => {
    const { result } = renderHook(() => useStateStream());
    const first = latest();
    first.emit('open');

    setVisibility('hidden');
    expect(first.closed).toBe(true);
    expect(FakeEventSource.instances).toHaveLength(1);
    expect(result.current.connected).toBe(false);

    setVisibility('visible');
    expect(FakeEventSource.instances).toHaveLength(2);
    expect(latest().closed).toBe(false);
    latest().emit('open');
    expect(result.current.connected).toBe(true);
  });

  it('does not open a stream for a tab that starts hidden', () => {
    visibility = 'hidden';
    renderHook(() => useStateStream());
    expect(FakeEventSource.instances).toHaveLength(0);

    setVisibility('visible');
    expect(FakeEventSource.instances).toHaveLength(1);
  });

  it('closes the stream on unmount', () => {
    const { unmount } = renderHook(() => useStateStream());
    unmount();
    expect(latest().closed).toBe(true);
  });
});
