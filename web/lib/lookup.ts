import { closeMatch, normalize, titleMatch } from '@/lib/nowPlaying';

export interface TrackInfo {
  artist: string;
  title: string;
  album: string | null;
  year: string | null;
  coverUrl: string | null;
  bio: { text: string; url: string } | null;
}

interface Options {
  fetchFn?: typeof fetch;
  timeoutMs?: number;
}

interface ItunesResult {
  artistName: string;
  trackName: string;
  collectionName?: string;
  releaseDate?: string;
  artworkUrl100?: string;
}

// Per page visit only: a reload starts empty and looks the current song up again.
const memory = new Map<string, TrackInfo | null>();

export function clearLookupCache(): void {
  memory.clear();
}

async function getJson(fetchFn: typeof fetch, url: string, signal: AbortSignal): Promise<unknown> {
  const res = await fetchFn(url, { signal });
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  return res.json();
}

async function findBio(
  fetchFn: typeof fetch,
  artist: string,
  signal: AbortSignal,
): Promise<TrackInfo['bio']> {
  try {
    const search = (await getJson(
      fetchFn,
      `https://en.wikipedia.org/w/api.php?action=query&list=search&srsearch=${encodeURIComponent(artist + ' music')}&srlimit=3&format=json&origin=*`,
      signal,
    )) as { query?: { search?: { title: string }[] } };
    const wanted = normalize(artist);
    const hit = (search.query?.search ?? []).find(
      (r) => !/discography/i.test(r.title) && normalize(r.title) === wanted,
    );
    if (!hit) return null;
    const summary = (await getJson(
      fetchFn,
      `https://en.wikipedia.org/api/rest_v1/page/summary/${encodeURIComponent(hit.title)}`,
      signal,
    )) as { type?: string; extract?: string; content_urls?: { desktop?: { page?: string } } };
    const url = summary.content_urls?.desktop?.page;
    if (summary.type !== 'standard' || !summary.extract || !url) return null;
    return { text: summary.extract, url };
  } catch {
    return null;
  }
}

// Rejects with 'timeout' (and aborts the requests) if `run` takes longer than `ms`.
async function withTimeout<T>(ms: number, run: (signal: AbortSignal) => Promise<T>): Promise<T> {
  const controller = new AbortController();
  let timer: ReturnType<typeof setTimeout> | undefined;
  const timeout = new Promise<never>((_, reject) => {
    timer = setTimeout(() => {
      controller.abort();
      reject(new Error('timeout'));
    }, ms);
  });
  try {
    return await Promise.race([run(controller.signal), timeout]);
  } finally {
    clearTimeout(timer);
  }
}

// iTunes and Wikipedia each get their own `timeoutMs`, so a slow bio never
// discards a song that already matched.
async function search(
  a: string,
  b: string,
  fetchFn: typeof fetch,
  timeoutMs: number,
): Promise<TrackInfo | null> {
  const data = (await withTimeout(timeoutMs, (signal) =>
    getJson(
      fetchFn,
      `https://itunes.apple.com/search?term=${encodeURIComponent(a + ' ' + b)}&entity=song&limit=5`,
      signal,
    ),
  )) as { results?: ItunesResult[] };
  const hit = (data.results ?? []).find(
    (r) =>
      (closeMatch(r.artistName, a) && titleMatch(r.trackName, b)) ||
      (closeMatch(r.artistName, b) && titleMatch(r.trackName, a)),
  );
  if (!hit) return null;
  const bio = await withTimeout(timeoutMs, (signal) =>
    findBio(fetchFn, hit.artistName, signal),
  ).catch(() => null);
  return {
    artist: hit.artistName,
    title: hit.trackName,
    album: hit.collectionName ?? null,
    year: hit.releaseDate ? hit.releaseDate.slice(0, 4) : null,
    coverUrl: hit.artworkUrl100 ? hit.artworkUrl100.replace('100x100bb', '300x300bb') : null,
    bio,
  };
}

export async function lookupTrack(
  a: string,
  b: string,
  opts: Options = {},
): Promise<TrackInfo | null> {
  if (!normalize(a) || !normalize(b)) return null;
  const key = `${normalize(a)}|${normalize(b)}`;
  if (memory.has(key)) return memory.get(key) ?? null;

  try {
    const info = await search(a, b, opts.fetchFn ?? fetch, opts.timeoutMs ?? 3000);
    memory.set(key, info);
    return info;
  } catch {
    return null;
  }
}
