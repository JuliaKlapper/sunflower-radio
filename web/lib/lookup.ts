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

const STORAGE_PREFIX = 'sunflower:lookup:v1:';
const memory = new Map<string, TrackInfo | null>();

function readStored(key: string): TrackInfo | null {
  try {
    const raw = localStorage.getItem(STORAGE_PREFIX + key);
    return raw ? (JSON.parse(raw) as TrackInfo) : null;
  } catch {
    return null;
  }
}

function writeStored(key: string, info: TrackInfo): void {
  try {
    localStorage.setItem(STORAGE_PREFIX + key, JSON.stringify(info));
  } catch {
    // storage unavailable or full: memory cache still works
  }
}

export function clearLookupCache(): void {
  memory.clear();
  try {
    for (const k of Object.keys(localStorage)) {
      if (k.startsWith(STORAGE_PREFIX)) localStorage.removeItem(k);
    }
  } catch {
    // ignore
  }
}

async function getJson(fetchFn: typeof fetch, url: string, signal: AbortSignal): Promise<unknown> {
  const res = await fetchFn(url, { signal });
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  return res.json();
}

// `failed` marks an HTTP/network error (as opposed to "no article"), so the
// track is kept in memory only and a later visit can try the bio again.
async function findBio(
  fetchFn: typeof fetch,
  artist: string,
  signal: AbortSignal,
): Promise<{ bio: TrackInfo['bio']; failed: boolean }> {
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
    if (!hit) return { bio: null, failed: false };
    const summary = (await getJson(
      fetchFn,
      `https://en.wikipedia.org/api/rest_v1/page/summary/${encodeURIComponent(hit.title)}`,
      signal,
    )) as { type?: string; extract?: string; content_urls?: { desktop?: { page?: string } } };
    const url = summary.content_urls?.desktop?.page;
    if (summary.type !== 'standard' || !summary.extract || !url) {
      return { bio: null, failed: false };
    }
    return { bio: { text: summary.extract, url }, failed: false };
  } catch {
    return { bio: null, failed: true };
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
): Promise<{ info: TrackInfo | null; persist: boolean }> {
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
  if (!hit) return { info: null, persist: false };
  const { bio, failed } = await withTimeout(timeoutMs, (signal) =>
    findBio(fetchFn, hit.artistName, signal),
  ).catch(() => ({ bio: null, failed: true }));
  return {
    info: {
      artist: hit.artistName,
      title: hit.trackName,
      album: hit.collectionName ?? null,
      year: hit.releaseDate ? hit.releaseDate.slice(0, 4) : null,
      coverUrl: hit.artworkUrl100 ? hit.artworkUrl100.replace('100x100bb', '300x300bb') : null,
      bio,
    },
    persist: !failed,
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
  const stored = readStored(key);
  if (stored) {
    memory.set(key, stored);
    return stored;
  }

  try {
    const { info, persist } = await search(a, b, opts.fetchFn ?? fetch, opts.timeoutMs ?? 3000);
    memory.set(key, info);
    if (info && persist) writeStored(key, info);
    return info;
  } catch {
    return null;
  }
}
