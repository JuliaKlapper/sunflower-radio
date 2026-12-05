import { execSync } from 'node:child_process';
import { mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import path from 'node:path';
import type { NextConfig } from 'next';
import { PHASE_PRODUCTION_BUILD } from 'next/constants';

// Static export: `next build` emits a fully static `out/` that the Pi's
// FastAPI process serves from `/` (no Node server on the Pi). This disables
// SSR/route handlers/streaming — the single sunflower screen is client-rendered
// and talks to `/api/*` over fetch + SSE.
const baseConfig: NextConfig = {
  output: 'export',
};

function gitShortHash(): string | null {
  try {
    return execSync('git rev-parse --short HEAD', {
      cwd: __dirname,
      stdio: ['ignore', 'pipe', 'ignore'],
    })
      .toString()
      .trim();
  } catch {
    return null; // building from a tarball without git
  }
}

// Every production build gets a unique id, baked into the JS and written to
// public/version.json (exported as out/version.json). The Pi reads that file and
// sends it on the SSE stream; a page whose baked-in id differs is an old copy from
// the browser cache. `next dev` gets no id, so it never shows a stale warning.
export default function config(phase: string): NextConfig {
  if (phase !== PHASE_PRODUCTION_BUILD) return baseConfig;

  // Next loads this config in several worker processes; they inherit the env, so
  // the first load's id is the one every process bakes in.
  process.env.SUNFLOWER_BUILD_ID ??= Date.now().toString(36);
  const build = process.env.SUNFLOWER_BUILD_ID;
  // Paths from __dirname, not the cwd: `next build web` from the repo root works too.
  const pkg = JSON.parse(readFileSync(path.join(__dirname, 'package.json'), 'utf8')) as {
    version: string;
  };
  const hash = gitShortHash();
  const version = hash ? `${pkg.version} · ${hash}` : pkg.version;

  const publicDir = path.join(__dirname, 'public');
  mkdirSync(publicDir, { recursive: true });
  writeFileSync(path.join(publicDir, 'version.json'), JSON.stringify({ build, version }));

  return { ...baseConfig, env: { NEXT_PUBLIC_BUILD_ID: build, NEXT_PUBLIC_VERSION: version } };
}
