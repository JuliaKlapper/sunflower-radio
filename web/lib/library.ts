export interface Library {
  name: string;
  searchUrl(query: string): string;
}

const ardSounds: Library = {
  name: 'ARD Sounds',
  searchUrl: (q) => `https://www.ardsounds.de/suche/${encodeURIComponent(q)}/`,
};

const orfSound: Library = {
  name: 'ORF Sound',
  searchUrl: (q) => `https://sound.orf.at/suche?q=${encodeURIComponent(q)}`,
};

const ARD_PREFIXES = [
  'dlf',
  'deutschlandfunk',
  'bayern 1',
  'bayern 2',
  'bayern 3',
  'br ',
  'br24',
  'br-klassik',
  'br klassik',
  'puls',
  'swr',
  'wdr',
  '1live',
  'cosmo',
  'hr1',
  'hr2',
  'hr3',
  'hr4',
  'hr-info',
  'hr info',
  'you fm',
  'ndr',
  'n-joy',
  'mdr',
  'jump',
  'sputnik',
  'rbb',
  'radioeins',
  'radio eins',
  'fritz',
  'antenne brandenburg',
  'bremen',
  'sr 1',
  'sr 2',
  'sr 3',
  'sr1',
  'sr2',
  'sr3',
];

const ORF_PREFIXES = ['fm4', 'ö1', 'oe1', 'ö3', 'oe3', 'orf'];

export function libraryFor(stationName: string): Library | null {
  const name = stationName.toLowerCase();
  if (ARD_PREFIXES.some((p) => name.startsWith(p))) return ardSounds;
  if (ORF_PREFIXES.some((p) => name.startsWith(p))) return orfSound;
  return null;
}

export function listenAgainLink(
  stationName: string,
  show: string,
): { label: string; href: string; mapped: boolean } {
  const library = libraryFor(stationName);
  if (library) {
    return {
      label: `Listen again in ${library.name}`,
      href: library.searchUrl(show),
      mapped: true,
    };
  }
  return {
    label: 'Search the web',
    href: 'https://duckduckgo.com/?q=' + encodeURIComponent(`"${stationName} ${show}"`),
    mapped: false,
  };
}
