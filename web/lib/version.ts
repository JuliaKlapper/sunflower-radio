import type { UiVersion } from './types';

// The build this page runs, baked in by `next build` (next.config.ts); null under
// `next dev` and in tests.
export function runningVersion(): UiVersion | null {
  const build = process.env.NEXT_PUBLIC_BUILD_ID;
  if (!build) return null;
  return { build, version: process.env.NEXT_PUBLIC_VERSION ?? '' };
}

// True when the Pi serves another build than the one running: this page is an old
// copy from the browser cache. Unknown on either side is never stale.
export function isStale(running: UiVersion | null, served: UiVersion | null): boolean {
  return running !== null && served !== null && running.build !== served.build;
}

// Reload with a query the cache has never seen, so the browser fetches the new page.
export function reloadFresh(build: string): void {
  window.location.replace(`${window.location.pathname}?v=${encodeURIComponent(build)}`);
}
