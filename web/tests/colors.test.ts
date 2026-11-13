import { describe, expect, it } from 'vitest';
import { stationColor, stationHue } from '@/lib/colors';

describe('station colours', () => {
  it('spreads hues 300 degrees from 330', () => {
    expect(stationHue(0, 24)).toBe(330);
    expect(stationHue(12, 24)).toBe(120);
  });

  it('never returns NaN for empty or single lists', () => {
    expect(stationHue(0, 0)).toBe(0);
    expect(stationHue(0, 1)).toBe(330);
  });

  it('builds an hsla colour', () => {
    expect(stationColor(0, 24, 0.5)).toBe('hsla(330, 90%, 60%, 0.5)');
  });
});
