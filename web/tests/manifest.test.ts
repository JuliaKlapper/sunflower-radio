import { readFileSync } from 'node:fs';
import path from 'node:path';
import { describe, expect, it } from 'vitest';
import manifest from '@/app/manifest';

const publicDir = path.join(__dirname, '..', 'public');

// A PNG's width and height sit at bytes 16-23 of its IHDR chunk.
function pngSize(file: string): string {
  const head = readFileSync(file).subarray(0, 24);
  return `${head.readUInt32BE(16)}x${head.readUInt32BE(20)}`;
}

describe('web app manifest', () => {
  const m = manifest();

  it('opens the radio as a standalone app at the root', () => {
    expect(m.name).toBe('Sunflower Radio');
    expect(m.start_url).toBe('/');
    expect(m.display).toBe('standalone');
  });

  it('lists the install sizes Chrome and Android need, plus a maskable icon', () => {
    const sizes = m.icons?.map((icon) => `${icon.sizes} ${icon.purpose ?? 'any'}`);
    expect(sizes).toEqual(['192x192 any', '512x512 any', '512x512 maskable']);
  });

  it('points every icon at a PNG in public/ of the size it claims', () => {
    for (const icon of m.icons ?? []) {
      expect(pngSize(path.join(publicDir, icon.src))).toBe(icon.sizes);
    }
  });
});
