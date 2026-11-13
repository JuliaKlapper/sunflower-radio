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

function router(itunesBody: unknown, wikiOk = true) {
  return vi.fn(async (input: RequestInfo | URL) => {
    const url = String(input);
    if (url.startsWith('https://itunes.apple.com/')) return Response.json(itunesBody);
    if (!wikiOk) throw new Error('offline');
    if (url.includes('list=search')) return Response.json(wikiSearch);
    if (url.includes('/page/summary/Muse%20(band)')) return Response.json(wikiSummary);
    return new Response('nope', { status: 404 });
  }) as unknown as typeof fetch;
}

beforeEach(() => clearLookupCache());
afterEach(() => {
  clearLookupCache();
  vi.restoreAllMocks();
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

  it('times out to null and does not cache', async () => {
    const hang = vi.fn(() => new Promise<Response>(() => {})) as unknown as typeof fetch;
    expect(await lookupTrack('Muse', 'Uprising', { fetchFn: hang, timeoutMs: 20 })).toBeNull();
    expect(await lookupTrack('Muse', 'Uprising', { fetchFn: hang, timeoutMs: 20 })).toBeNull();
    expect(hang).toHaveBeenCalledTimes(2);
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

  it('survives localStorage throwing', async () => {
    vi.spyOn(Storage.prototype, 'getItem').mockImplementation(() => {
      throw new Error('blocked');
    });
    vi.spyOn(Storage.prototype, 'setItem').mockImplementation(() => {
      throw new Error('blocked');
    });
    const info = await lookupTrack('Muse', 'Uprising', {
      fetchFn: router(itunes('Muse', 'Uprising')),
    });
    expect(info?.title).toBe('Uprising');
  });

  it('does not look up empty text', async () => {
    const fetchFn = router(itunes('', ''));
    expect(await lookupTrack('', '', { fetchFn })).toBeNull();
    expect(fetchFn).not.toHaveBeenCalled();
  });
});
