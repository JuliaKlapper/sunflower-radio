import { describe, expect, it } from 'vitest';
import { libraryFor, listenAgainLink } from '@/lib/library';

describe('libraryFor', () => {
  it('maps station prefixes to a library', () => {
    expect(libraryFor('Bayern 2')?.name).toBe('ARD Sounds');
    expect(libraryFor('DLF Kultur')?.name).toBe('ARD Sounds');
    expect(libraryFor('FM4')?.name).toBe('ORF Sound');
  });

  it('returns null for unmapped stations', () => {
    expect(libraryFor('Schwarzwaldradio')).toBeNull();
    expect(libraryFor('Hitradio Ö3')).toBeNull(); // prefix rule, documented limitation
  });
});

describe('listenAgainLink', () => {
  it('links to the library search when mapped', () => {
    expect(listenAgainLink('Bayern 2', 'radioWissen')).toEqual({
      label: 'Listen again in ARD Sounds',
      href: 'https://www.ardsounds.de/suche/radioWissen/',
      mapped: true,
    });
  });

  it('falls back to a web search when unmapped', () => {
    expect(listenAgainLink('Antenne Bayern', 'Morningshow')).toEqual({
      label: 'Search the web',
      mapped: false,
      href: 'https://duckduckgo.com/?q=%22Antenne%20Bayern%20Morningshow%22',
    });
  });
});
