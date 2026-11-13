import { closeMatch, normalize } from '@/lib/nowPlaying';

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
      (r) => !/discography/i.test(r.title) && normalize(r.title).startsWith(wanted),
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

async function search(
  a: string,
  b: string,
  fetchFn: typeof fetch,
  signal: AbortSignal,
): Promise<TrackInfo | null> {
  const data = (await getJson(
    fetchFn,
    `https://itunes.apple.com/search?term=${encodeURIComponent(a + ' ' + b)}&entity=song&limit=5`,
    signal,
  )) as { results?: ItunesResult[] };
  const hit = (data.results ?? []).find(
    (r) =>
      (closeMatch(r.artistName, a) && closeMatch(r.trackName, b)) ||
      (closeMatch(r.artistName, b) && closeMatch(r.trackName, a)),
  );
  if (!hit) return null;
  return {
    artist: hit.artistName,
    title: hit.trackName,
    album: hit.collectionName ?? null,
    year: hit.releaseDate ? hit.releaseDate.slice(0, 4) : null,
    coverUrl: hit.artworkUrl100 ? hit.artworkUrl100.replace('100x100bb', '300x300bb') : null,
    bio: await findBio(fetchFn, hit.artistName, signal),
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

  const fetchFn = opts.fetchFn ?? fetch;
  const controller = new AbortController();
  let timer: ReturnType<typeof setTimeout> | undefined;
  const timeout = new Promise<never>((_, reject) => {
    timer = setTimeout(() => {
      controller.abort();
      reject(new Error('timeout'));
    }, opts.timeoutMs ?? 3000);
  });
  try {
    const info = await Promise.race([search(a, b, fetchFn, controller.signal), timeout]);
    memory.set(key, info);
    if (info) writeStored(key, info);
    return info;
  } catch {
    return null;
  } finally {
    clearTimeout(timer);
  }
}
