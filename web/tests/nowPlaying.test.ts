import { describe, expect, it } from 'vitest';
import { closeMatch, splitText } from '@/lib/nowPlaying';

describe('splitText', () => {
  it('splits artist and title at the first separator', () => {
    expect(splitText('Arcade Fire - Everything Now')).toEqual({
      primary: 'Arcade Fire',
      secondary: 'Everything Now',
    });
    expect(splitText('radioWissen – Die Geschichte der Glühbirne')).toEqual({
      primary: 'radioWissen',
      secondary: 'Die Geschichte der Glühbirne',
    });
  });

  it('splits only once', () => {
    expect(splitText('Dlf – Nachrichten – Wetter')).toEqual({
      primary: 'Dlf',
      secondary: 'Nachrichten – Wetter',
    });
  });

  it('strips a leading label', () => {
    expect(splitText('Jetzt läuft: Muse - Uprising')).toEqual({
      primary: 'Muse',
      secondary: 'Uprising',
    });
  });

  it('does not split without a separator or with an empty part', () => {
    expect(splitText('Nachrichten')).toEqual({ primary: 'Nachrichten', secondary: null });
    expect(splitText(' - Title')).toEqual({ primary: '- Title', secondary: null });
    expect(splitText('AC/DC')).toEqual({ primary: 'AC/DC', secondary: null });
  });
});

describe('closeMatch', () => {
  it('ignores diacritics, brackets, features and co-artists', () => {
    expect(closeMatch('Beyoncé', 'Beyonce')).toBe(true);
    expect(closeMatch('Blinding Lights (Radio Edit)', 'Blinding Lights')).toBe(true);
    expect(closeMatch('Dua Lipa feat. DaBaby', 'Dua Lipa')).toBe(true);
    expect(closeMatch('Calvin Harris & Ellie Goulding', 'Calvin Harris')).toBe(true);
  });

  it('rejects unrelated and too-short prefix matches', () => {
    expect(closeMatch('radioWissen', 'Radio Gaga')).toBe(false);
    expect(closeMatch('Die Geschichte der Glühbirne', 'Die')).toBe(false);
  });
});
