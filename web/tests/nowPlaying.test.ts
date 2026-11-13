import { describe, expect, it } from 'vitest';
import { chooseDisplay, closeMatch, HOLD_MS, splitText, type Held } from '@/lib/nowPlaying';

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

describe('chooseDisplay', () => {
  const T = (m: number) => m * 60_000;
  const track = {
    artist: 'Muse',
    title: 'Uprising',
    album: 'The Resistance',
    year: '2009',
    coverUrl: null,
    bio: null,
  };
  const held: Held = { text: 'Muse - Uprising', track, lastSeen: T(0) };

  it('null text hides the card', () => {
    expect(chooseDisplay(null, null, held, T(1))).toEqual({ display: null, held });
  });

  it('confirmed text shows music', () => {
    const r = chooseDisplay('Muse - Uprising', track, null, T(5));
    expect(r.display).toEqual({ kind: 'music', text: 'Muse - Uprising', track });
    expect(r.held).toEqual({ text: 'Muse - Uprising', track, lastSeen: T(5) });
  });

  it('a slogan after a confirmed song keeps the song', () => {
    const r = chooseDisplay('Slogan', null, held, T(3));
    expect(r.display).toEqual({ kind: 'music', text: 'Muse - Uprising', track });
    expect(r.held).toBe(held);
  });

  it('the held song expires after 10 minutes', () => {
    expect(HOLD_MS).toBe(T(10));
    const r = chooseDisplay('Slogan', null, held, T(10));
    expect(r.display).toEqual({
      kind: 'neutral',
      text: 'Slogan',
      primary: 'Slogan',
      secondary: null,
    });
    expect(r.held).toBeNull();
  });

  it('the song text reappearing refreshes the hold', () => {
    const r = chooseDisplay('Muse - Uprising', null, held, T(9));
    expect(r.display).toMatchObject({ kind: 'music', track });
    expect(r.held?.lastSeen).toBe(T(9));
  });

  it('unconfirmed text without a hold is neutral with primary/secondary', () => {
    const r = chooseDisplay('radioWissen - Glühbirne', null, null, T(1));
    expect(r.display).toEqual({
      kind: 'neutral',
      text: 'radioWissen - Glühbirne',
      primary: 'radioWissen',
      secondary: 'Glühbirne',
    });
    expect(r.held).toBeNull();
  });
});
