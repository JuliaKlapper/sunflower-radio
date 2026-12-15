# Sunflower Radio — guide for coding agents

A DAB+ radio controller for the Raspberry Pi with uGreen's DAB+ board. One async
Python service owns the proprietary `radio_cli` binary, the rotary encoder and a
FastAPI HTTP + Server-Sent Events API. It also serves a statically exported
Next.js UI. The knob and the web UI are equal control surfaces; the server is the
single source of truth and pushes every state change to all clients over SSE.

See `README.md` for hardware, install and usage.

## Layout

- `pi-backend/` — the Python service (`sunflower_radio/` package, `tests/`), managed with uv.
- `web/` — the Next.js UI, static export to `web/out/`, served by the Python service at `/`.
- `tools/` — `check` (quality gate), `setup`, `install`, `deploy`, `restart`, `logs`, `smoke`, `network-setup`.
- `files/` — the systemd unit that `tools/install` copies to `/etc`.

## Quality gate

After any code change run `tools/check` and loop until it is green. Never commit
while it is red.

- `tools/check pi-backend` / `tools/check web` — one component only.
- `tools/check --fast` — lint, types and unit tests without Playwright; the pre-commit hook runs this.
- `tools/check --fix` — apply safe auto-fixes (ruff, eslint, prettier), then re-check.
- `tools/setup` — once after cloning, wires the pre-commit hook.

CI runs the full `tools/check` plus a gitleaks scan on pushes to `main` and on pull requests.

## pi-backend

Python 3.11 (matches the Pi). `uv sync`, then `uv run pytest`, `uv run ruff check .`,
`uv run mypy .` (strict).

Hexagonal architecture; the folder is the layer and every import points inward.
`tests/test_architecture.py` enforces it.

- `domain/` — pure entities and rules: `Station`, `RadioState` (volume clamp,
  0-100 → 0-63 board volume, station wraparound, selection reconciliation).
- `application/` — `ports.py` (the Protocols the core needs) and `dispatch.py`
  (event or command → state change → board call → publish). `run()` coalesces
  queued knob clicks (one `set_volume`; in TUNER mode the selection is broadcast
  at once and the tune waits until the knob rests). Knob and HTTP commands
  (not scan) cancel the poll's slow `station_text()` read to get the board.
- `infrastructure/inbound/` — `api.py` (FastAPI routes, SSE, static UI, cache
  headers) and `events.py` (evdev decode for the knob).
- `infrastructure/outbound/` — `radio_cli.py` (the board adapter, scan parsing,
  EBU Latin text), `settings.py` (atomic JSON store), `broadcaster.py` (SSE
  fan-out, coalesce-to-latest per client).
- `__main__.py` — composition root only, no radio logic.

`evdev` is Linux-only; only `EvdevEventSource` may import it, lazily.

## web

`npm --prefix web ci`, then `npm run lint`, `typecheck`, `test` (vitest),
`test:e2e` (Playwright), `build` (static export).

- `app/page.tsx` wires state and commands to the components in `components/`.
- `lib/useStateStream.ts` subscribes to `/api/events`; `lib/api.ts` sends commands.
- `lib/lookup.ts` fetches cover and artist bio from iTunes Search and Wikipedia,
  directly from the browser, never through the Pi.

## Conventions

- TDD: write the failing test first. Test the core against in-memory fakes of the
  ports, never subclasses of adapters. The integration tests drive the fake
  binary in `pi-backend/tests/fixtures/`; fixtures never live under the shipped package.
- The API wire contract is additive only; `web/lib/types.ts` mirrors it.
- The volume slider freezes server reconciliation while it is being dragged.
- Colours come from the CSS tokens in `web/app/globals.css`, never hard-coded.
- Conventional commits (`feat:`, `fix:`, `docs:`, `chore(tools):`, …).
- Personal hosts and WiFi names live in the gitignored `tools/pi.env`, never in the repo.

## radio_cli

`/usr/local/sbin/radio_cli`, installed separately from uGreen. Flags used:
`-b D -o 0` boot, `-k` stop, `-l <0-63>` volume,
`-c <compid> -e <srvid> -f <tune_idx> -p` tune, `-b D -u` full scan (about 30 s;
writes `ensemblescan__.json` to the working directory, not stdout).
