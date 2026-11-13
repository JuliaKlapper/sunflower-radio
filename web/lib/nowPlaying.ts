const LABEL = /^\s*(now playing|jetzt läuft|aktueller titel|on air):\s*/i;
const SEPARATORS = [' - ', ' – ', ' — ', ' / ', ' | '];
const FEAT_CUTS = [' feat. ', ' feat ', ' ft. ', ' ft '];
const ARTIST_CUTS = [' & ', ' x ', ' and ', ' und ', ', '];

/** Split "Artist - Title" style radio text once at the first separator. */
export function splitText(text: string): { primary: string; secondary: string | null } {
  const whole = text.replace(LABEL, '').trim();
  let at = -1;
  let len = 0;
  for (const sep of SEPARATORS) {
    const i = whole.indexOf(sep);
    if (i !== -1 && (at === -1 || i < at)) {
      at = i;
      len = sep.length;
    }
  }
  if (at === -1) return { primary: whole, secondary: null };
  const primary = whole.slice(0, at).trim();
  const secondary = whole.slice(at + len).trim();
  if (!primary || !secondary) return { primary: whole, secondary: null };
  return { primary, secondary };
}

export function normalize(s: string): string {
  let out = s
    .normalize('NFD')
    .replace(/\p{M}/gu, '')
    .toLowerCase()
    .replace(/\([^)]*\)|\[[^\]]*\]/g, '');
  for (const cut of FEAT_CUTS) {
    const i = out.indexOf(cut);
    if (i !== -1) out = out.slice(0, i);
  }
  return out.replace(/[^\p{L}\p{N}]+/gu, ' ').trim();
}

function primaryArtist(s: string): string {
  let raw = s.toLowerCase();
  for (const cut of ARTIST_CUTS) {
    const i = raw.indexOf(cut);
    if (i !== -1) raw = raw.slice(0, i);
  }
  return normalize(raw);
}

export function closeMatch(a: string, b: string): boolean {
  const x = normalize(a);
  const y = normalize(b);
  if (x === y) return true;
  const [short, long] = x.length <= y.length ? [x, y] : [y, x];
  if (short.length >= 4 && long.startsWith(short)) return true;
  const px = primaryArtist(a);
  const py = primaryArtist(b);
  return px !== '' && px === py;
}
