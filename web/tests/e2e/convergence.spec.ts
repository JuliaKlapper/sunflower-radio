import { test, expect, type Page } from '@playwright/test';

// Server-authoritative SSE convergence: a change on ONE client must appear
// on every other client live via the stream — no polling, no client re-fetch.
// The backend is the real Python service (fake radio_cli); see playwright.config.

async function waitLive(page: Page): Promise<void> {
  await expect(page.getByTestId('connection')).toHaveText('live');
}

// Populate the backend station list so both clients render the dial. A fresh scan
// reconciles the selection to index 0 (no persisted selection guaranteed).
test.beforeEach(async ({ request }) => {
  await request.post('/api/scan');
});

test('a station change in one client converges live on another via SSE', async ({ browser }) => {
  const ctxA = await browser.newContext();
  const ctxB = await browser.newContext();
  // The now-playing lookup must never need the internet in e2e.
  await ctxA.route(/itunes\.apple\.com|wikipedia\.org/, (r) => r.abort());
  await ctxB.route(/itunes\.apple\.com|wikipedia\.org/, (r) => r.abort());
  const pageA = await ctxA.newPage();
  const pageB = await ctxB.newPage();
  await pageA.goto('/');
  await pageB.goto('/');
  await waitLive(pageA);
  await waitLive(pageB);

  const before = (await pageB.getByTestId('sunflower-center').textContent()) ?? '';

  // Change the station on A only (immediate tune via the back/next nav). A reflects the
  // change through its own SSE stream (not the POST echo), so wait for that first.
  await pageA.getByRole('button', { name: 'Next station' }).click();
  await expect(pageA.getByTestId('sunflower-center')).not.toHaveText(before);
  const afterA = (await pageA.getByTestId('sunflower-center').textContent()) ?? '';

  // B converges to A's new selection purely via SSE — B never re-fetched.
  await expect(pageB.getByTestId('sunflower-center')).toHaveText(afterA);

  await ctxA.close();
  await ctxB.close();
});

test('a volume change in one client converges live, and a reconnect resyncs', async ({
  browser,
}) => {
  const ctxA = await browser.newContext();
  const ctxB = await browser.newContext();
  // The now-playing lookup must never need the internet in e2e.
  await ctxA.route(/itunes\.apple\.com|wikipedia\.org/, (r) => r.abort());
  await ctxB.route(/itunes\.apple\.com|wikipedia\.org/, (r) => r.abort());
  const pageA = await ctxA.newPage();
  const pageB = await ctxB.newPage();
  await pageA.goto('/');
  await pageB.goto('/');
  await waitLive(pageA);
  await waitLive(pageB);

  // Pick a target distinct from the current volume so the change is observable.
  const cur = await pageA.getByTestId('volume-value').textContent();
  const target = parseInt(cur ?? '0', 10) >= 50 ? '30' : '70';

  // Drag-free set on A's slider → debounced commit → SSE fan-out.
  await pageA.getByLabel('Volume').fill(target);
  await expect(pageB.getByTestId('volume-value')).toHaveText(`${target}%`);

  // Reconnect: a fresh EventSource replays the current state on connect (the
  // equivalent of GET /api/state), so B resyncs after a dropped stream.
  await pageB.reload();
  await waitLive(pageB);
  await expect(pageB.getByTestId('volume-value')).toHaveText(`${target}%`);

  await ctxA.close();
  await ctxB.close();
});

test('hovering a petal shows its station name', async ({ page, request }) => {
  const stations = (await (await request.get('/api/stations')).json()) as {
    id: number;
    name: string;
  }[];
  await page.route(/itunes\.apple\.com|wikipedia\.org/, (r) => r.abort());
  await page.goto('/');
  await waitLive(page);
  await page.hover('[data-testid="dot-1"]');
  const tooltip = page.getByTestId('petal-tooltip');
  await expect(tooltip).toBeVisible();
  await expect(tooltip).toContainText(stations.find((s) => s.id === 1)!.name);
});

test('the station list arrives over the stream, without a /api/stations fetch', async ({
  page,
}) => {
  // A fetch queued behind other tabs' streams never answered (Chrome's 6-per-host
  // limit); the page must not depend on it.
  let fetched = false;
  await page.route('**/api/stations', (r) => {
    fetched = true;
    return r.abort();
  });
  await page.route(/itunes\.apple\.com|wikipedia\.org/, (r) => r.abort());
  await page.goto('/');
  await waitLive(page);
  await expect(page.getByTestId('dot-1')).toBeVisible();
  expect(fetched).toBe(false);
});
