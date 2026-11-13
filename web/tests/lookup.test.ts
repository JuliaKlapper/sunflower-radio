import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { clearLookupCache, lookupTrack } from '@/lib/lookup';

const itunes = (artistName: string, trackName: string) => ({
  resultCount: 1,
  results: [
    {
      artistName,
      trackName,
      collectionName: 'The Resistance',
      releaseDate: '2009-09-14T07:00:00Z',
      artworkUrl100: 'https://is1.mzstatic.com/image/thumb/x/100x100bb.jpg',
    },
  ],
});

const wikiSearch = {
  query: { search: [{ title: 'Muse discography' }, { title: 'Muse (band)' }] },
};
const wikiSummary = {
  type: 'standard',
  extract: 'Muse are an English rock band.',
  content_urls: { desktop: { page: 'https://en.wikipedia.org/wiki/Muse_(band)' } },
};

function router(itunesBody: unknown, wikiOk = true, searchBody: unknown = wikiSearch) {
  return vi.fn(async (input: RequestInfo | URL) => {
    const url = String(input);
    if (url.startsWith('https://itunes.apple.com/')) return Response.json(itunesBody);
    if (!wikiOk) throw new Error('offline');
    if (url.includes('list=search')) return Response.json(searchBody);
    if (url.includes('/page/summary/Muse%20(band)')) return Response.json(wikiSummary);
    if (url.includes('/page/summary/Kings%20of%20Leon')) {
      return Response.json({ ...wikiSummary, extract: 'Kings of Leon are an American band.' });
    }
    return new Response('nope', { status: 404 });
  }) as unknown as typeof fetch;
}

beforeEach(() => clearLookupCache());
afterEach(() => {
  clearLookupCache();
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

describe('lookupTrack', () => {
  it('accepts a matching song and fills album, year, 300px cover and bio', async () => {
    const info = await lookupTrack('Muse', 'Uprising', {
      fetchFn: router(itunes('Muse', 'Uprising')),
    });
    expect(info).toEqual({
      artist: 'Muse',
      title: 'Uprising',
      album: 'The Resistance',
      year: '2009',
      coverUrl: 'https://is1.mzstatic.com/image/thumb/x/300x300bb.jpg',
      bio: {
        text: 'Muse are an English rock band.',
        url: 'https://en.wikipedia.org/wiki/Muse_(band)',
      },
    });
  });

  it('accepts reversed "Title - Artist" order', async () => {
    const info = await lookupTrack('Uprising', 'Muse', {
      fetchFn: router(itunes('Muse', 'Uprising')),
    });
    expect(info?.artist).toBe('Muse');
  });

  it('rejects a talk show whose search hits a different song', async () => {
    const info = await lookupTrack('radioWissen', 'Die Geschichte der Glühbirne', {
      fetchFn: router(itunes('Queen', 'Radio Gaga')),
    });
    expect(info).toBeNull();
  });

  it('returns the track with bio null when Wikipedia fails', async () => {
    const info = await lookupTrack('Muse', 'Uprising', {
      fetchFn: router(itunes('Muse', 'Uprising'), false),
    });
    expect(info?.title).toBe('Uprising');
    expect(info?.bio).toBeNull();
  });

  it('keeps results in memory only, never in localStorage', async () => {
    const touched = vi.fn(() => {
      throw new Error('storage must not be used');
    });
    vi.stubGlobal('localStorage', { getItem: touched, setItem: touched, removeItem: touched });
    const fetchFn = router(itunes('Muse', 'Uprising'));
    await lookupTrack('Muse', 'Uprising', { fetchFn });
    const again = await lookupTrack('Muse', 'Uprising', { fetchFn });
    expect(again?.title).toBe('Uprising');
    expect(touched).not.toHaveBeenCalled();
  });

  it('rejects a Wikipedia title that only starts with the artist name', async () => {
    const info = await lookupTrack('Kings', 'Hello', {
      fetchFn: router(itunes('Kings', 'Hello'), true, {
        query: { search: [{ title: 'Kings of Leon' }] },
      }),
    });
    expect(info?.title).toBe('Hello');
    expect(info?.bio).toBeNull();
  });

  it('iTunes rejecting at once gives null and is not cached', async () => {
    const fail = vi.fn(async () => {
      throw new Error('offline');
    }) as unknown as typeof fetch;
    expect(await lookupTrack('Muse', 'Uprising', { fetchFn: fail })).toBeNull();
    expect(await lookupTrack('Muse', 'Uprising', { fetchFn: fail })).toBeNull();
    expect(fail).toHaveBeenCalledTimes(2);
  });

  it('iTunes non-OK response gives null and is not cached', async () => {
    const bad = vi.fn(async () => new Response('err', { status: 500 })) as unknown as typeof fetch;
    expect(await lookupTrack('Muse', 'Uprising', { fetchFn: bad })).toBeNull();
    expect(await lookupTrack('Muse', 'Uprising', { fetchFn: bad })).toBeNull();
    expect(bad).toHaveBeenCalledTimes(2);
  });

  it('times out to null and does not cache', async () => {
    const hang = vi.fn(() => new Promise<Response>(() => {})) as unknown as typeof fetch;
    expect(await lookupTrack('Muse', 'Uprising', { fetchFn: hang, timeoutMs: 20 })).toBeNull();
    expect(await lookupTrack('Muse', 'Uprising', { fetchFn: hang, timeoutMs: 20 })).toBeNull();
    expect(hang).toHaveBeenCalledTimes(2);
  });

  it('keeps the iTunes match with bio null when Wikipedia hangs past the timeout', async () => {
    const fetchFn = vi.fn((input: RequestInfo | URL) =>
      String(input).startsWith('https://itunes.apple.com/')
        ? Promise.resolve(Response.json(itunes('Muse', 'Uprising')))
        : new Promise<Response>(() => {}),
    ) as unknown as typeof fetch;
    const info = await lookupTrack('Muse', 'Uprising', { fetchFn, timeoutMs: 20 });
    expect(info?.title).toBe('Uprising');
    expect(info?.bio).toBeNull();
  });

  it('rejects a song whose title only starts like the radio title', async () => {
    expect(
      await lookupTrack('Adele', 'Love', { fetchFn: router(itunes('Adele', 'Lovely Day')) }),
    ).toBeNull();
    expect(
      await lookupTrack('Muse', 'Love and War', {
        fetchFn: router(itunes('Muse', 'Love and Peace')),
      }),
    ).toBeNull();
  });

  it('accepts an iTunes title with a " - Remastered" style suffix', async () => {
    const info = await lookupTrack('Muse', 'Uprising', {
      fetchFn: router(itunes('Muse', 'Uprising - Remastered 2019')),
    });
    expect(info?.title).toBe('Uprising - Remastered 2019');
  });

  it('caches found results', async () => {
    const fetchFn = router(itunes('Muse', 'Uprising'));
    await lookupTrack('Muse', 'Uprising', { fetchFn });
    const calls = vi.mocked(fetchFn).mock.calls.length;
    const again = await lookupTrack('Muse', 'Uprising', { fetchFn });
    expect(again?.title).toBe('Uprising');
    expect(vi.mocked(fetchFn).mock.calls.length).toBe(calls);
    expect(
      vi.mocked(fetchFn).mock.calls.filter(([u]) => String(u).includes('itunes')),
    ).toHaveLength(1);
  });

  it('does not look up empty text', async () => {
    const fetchFn = router(itunes('', ''));
    expect(await lookupTrack('', '', { fetchFn })).toBeNull();
    expect(fetchFn).not.toHaveBeenCalled();
  });
});
