import { execSync } from 'node:child_process';
import { mkdirSync, writeFileSync } from 'node:fs';
import type { NextConfig } from 'next';
import pkg from './package.json';

// Every build gets a unique id, baked into the JS and written to public/version.json
// (exported as out/version.json). The Pi reads that file and sends it on the SSE
// stream; a page whose baked-in id differs is an old copy from the browser cache.
function gitShortHash(): string | null {
  try {
    return execSync('git rev-parse --short HEAD', { stdio: ['ignore', 'pipe', 'ignore'] })
      .toString()
      .trim();
  } catch {
    return null; // building from a tarball without git
  }
}

const hash = gitShortHash();
// Next loads this config in several worker processes; they inherit the env, so the
// first load's id is the one every process bakes in.
process.env.SUNFLOWER_BUILD_ID ??= Date.now().toString(36);
const build = process.env.SUNFLOWER_BUILD_ID;
const version = hash ? `${pkg.version} · ${hash}` : pkg.version;
mkdirSync('public', { recursive: true });
writeFileSync('public/version.json', JSON.stringify({ build, version }));

// Static export: `next build` emits a fully static `out/` that the Pi's
// FastAPI process serves from `/` (no Node server on the Pi). This disables
// SSR/route handlers/streaming — the single sunflower screen is client-rendered
// and talks to `/api/*` over fetch + SSE.
const nextConfig: NextConfig = {
  output: 'export',
  env: {
    NEXT_PUBLIC_BUILD_ID: build,
    NEXT_PUBLIC_VERSION: version,
  },
};

export default nextConfig;
