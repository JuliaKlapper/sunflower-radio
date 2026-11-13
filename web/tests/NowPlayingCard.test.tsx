import { act, render, screen } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import type { TrackInfo } from '@/lib/lookup';

const { lookupTrack } = vi.hoisted(() => ({ lookupTrack: vi.fn() }));
vi.mock('@/lib/lookup', () => ({ lookupTrack }));

import { NowPlayingCard } from '@/components/NowPlayingCard';
import { useNowPlaying } from '@/lib/useNowPlaying';

function deferred<T>() {
  let resolve!: (value: T) => void;
  const promise = new Promise<T>((r) => {
    resolve = r;
  });
  return { promise, resolve };
}

const TRACK: TrackInfo = {
  artist: 'Arcade Fire',
  title: 'Everything Now',
  album: 'Everything Now',
  year: '2017',
  coverUrl: 'https://example.com/cover.jpg',
  bio: {
    text: 'Canadian indie rock band from Montreal.',
    url: 'https://en.wikipedia.org/wiki/Arcade_Fire',
  },
};

// Drives the card through the real hook, as page.tsx does.
function Harness({ text, stationId = 0 }: { text: string | null; stationId?: number }) {
  const display = useNowPlaying(text, stationId);
  return <NowPlayingCard display={display} stationName="FM4" stationIndex={0} stationCount={3} />;
}

beforeEach(() => {
  lookupTrack.mockReset();
  lookupTrack.mockResolvedValue(null);
});

describe('NowPlayingCard', () => {
  it('music display shows cover, title, artist, album · year and bio link', () => {
    render(
      <NowPlayingCard
        display={{ kind: 'music', text: 'Arcade Fire - Everything Now', track: TRACK }}
        stationName="FM4"
        stationIndex={0}
        stationCount={3}
      />,
    );
    const card = screen.getByTestId('now-playing');
    const img = card.querySelector('img') as HTMLImageElement;
    expect(img).toHaveAttribute('src', TRACK.coverUrl);
    expect(img).toHaveAttribute('alt', '');
    expect(card).toHaveTextContent('Everything Now');
    expect(card).toHaveTextContent('Arcade Fire');
    expect(card).toHaveTextContent('Everything Now · 2017');
    expect(card).toHaveTextContent('Canadian indie rock band');
    const more = screen.getByRole('link', { name: /Wikipedia · more/ });
    expect(more).toHaveAttribute('href', TRACK.bio!.url);
    expect(more).toHaveAttribute('target', '_blank');
    expect(more).toHaveAttribute('rel', 'noreferrer');
  });

  it('omits the Wikipedia link unless the bio url is https', () => {
    for (const url of ['javascript:alert(1)', 'http://en.wikipedia.org/wiki/Arcade_Fire']) {
      const { unmount } = render(
        <NowPlayingCard
          display={{
            kind: 'music',
            text: 'Arcade Fire - Everything Now',
            track: { ...TRACK, bio: { text: 'Canadian indie rock band.', url } },
          }}
          stationName="FM4"
          stationIndex={0}
          stationCount={3}
        />,
      );
      expect(screen.getByTestId('now-playing')).toHaveTextContent('Canadian indie rock band.');
      expect(screen.queryByRole('link', { name: /Wikipedia · more/ })).toBeNull();
      unmount();
    }
  });

  it('neutral display on Bayern 2 shows ON AIR, the two parts and an ARD Sounds link to /suche/radioWissen/', () => {
    render(
      <NowPlayingCard
        display={{
          kind: 'neutral',
          text: 'radioWissen – Die Geschichte der Glühbirne',
          primary: 'radioWissen',
          secondary: 'Die Geschichte der Glühbirne',
        }}
        stationName="Bayern 2"
        stationIndex={1}
        stationCount={3}
      />,
    );
    const card = screen.getByTestId('now-playing');
    expect(card).toHaveTextContent('ON AIR');
    expect(card).toHaveTextContent('radioWissen');
    expect(card).toHaveTextContent('Die Geschichte der Glühbirne');
    const link = screen.getByRole('link', { name: /Listen again in ARD Sounds/ });
    expect(link.getAttribute('href')).toContain('/suche/radioWissen/');
    expect(link).toHaveAttribute('target', '_blank');
    expect(card.querySelector('img')).toBeNull();
  });

  it('neutral display on an unmapped station has no ON AIR and a "Search the web" link', () => {
    render(
      <NowPlayingCard
        display={{
          kind: 'neutral',
          text: 'Sweet Caroline - Neil Diamond',
          primary: 'Sweet Caroline',
          secondary: 'Neil Diamond',
        }}
        stationName="Schwarzwaldradio"
        stationIndex={2}
        stationCount={3}
      />,
    );
    const card = screen.getByTestId('now-playing');
    expect(card).not.toHaveTextContent('ON AIR');
    expect(screen.getByRole('link', { name: /Search the web/ })).toBeInTheDocument();
  });

  it('hidden when stationText is null', () => {
    render(<Harness text={null} />);
    expect(screen.queryByTestId('now-playing')).toBeNull();
    expect(lookupTrack).not.toHaveBeenCalled();
  });

  it('a stale lookup result for an old text is ignored', async () => {
    const a = deferred<TrackInfo | null>();
    const b = deferred<TrackInfo | null>();
    lookupTrack.mockReturnValueOnce(a.promise).mockReturnValueOnce(b.promise);

    const { rerender } = render(<Harness text="Arcade Fire - Everything Now" />);
    expect(lookupTrack).toHaveBeenCalledWith('Arcade Fire', 'Everything Now');
    rerender(<Harness text="radioWissen – Die Geschichte der Glühbirne" />);

    await act(async () => {
      a.resolve(TRACK);
      await a.promise;
    });

    const card = screen.getByTestId('now-playing');
    expect(card).toHaveTextContent('radioWissen');
    expect(card).not.toHaveTextContent('Arcade Fire');
    expect(card.querySelector('img')).toBeNull();
  });

  it('a confirmed lookup for the current text shows the music card', async () => {
    const a = deferred<TrackInfo | null>();
    lookupTrack.mockReturnValueOnce(a.promise);
    render(<Harness text="Arcade Fire - Everything Now" />);
    await act(async () => {
      a.resolve(TRACK);
      await a.promise;
    });
    expect(screen.getByTestId('now-playing').querySelector('img')).toHaveAttribute(
      'src',
      TRACK.coverUrl,
    );
  });

  it('a station change drops the held track', async () => {
    const a = deferred<TrackInfo | null>();
    lookupTrack.mockReturnValueOnce(a.promise).mockResolvedValueOnce(null);
    const { rerender } = render(<Harness text="Arcade Fire - Everything Now" stationId={0} />);
    await act(async () => {
      a.resolve(TRACK);
      await a.promise;
    });
    expect(screen.getByTestId('now-playing').querySelector('img')).not.toBeNull();

    await act(async () => {
      rerender(<Harness text="radioWissen – Die Geschichte der Glühbirne" stationId={1} />);
    });

    const card = screen.getByTestId('now-playing');
    expect(card).toHaveTextContent('radioWissen');
    expect(card).not.toHaveTextContent('Arcade Fire');
    expect(card.querySelector('img')).toBeNull();
  });

  it('no text without a separator → no lookup call', () => {
    render(<Harness text="Nachrichten" />);
    expect(lookupTrack).not.toHaveBeenCalled();
    expect(screen.getByTestId('now-playing')).toHaveTextContent('Nachrichten');
  });
});
