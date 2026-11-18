"""Composition root for the sunflower-radio service.

Wires the async core AND the HTTP/SSE layer into one `asyncio` process: it
resolves the `radio_cli` path, restores persisted volume + selection,
reconciles the selection against the cached station list via the helper
(ServId → Label → fall back to index 0 + advisory) BEFORE tuning, boots the board,
applies the restored state, then runs the rotary event loop and the FastAPI/SSE
server concurrently. A missing/empty station list boots into the "no stations —
rescan" state rather than crashing. SIGTERM/SIGINT trigger a graceful board
shutdown + settings save (the systemd `ExecStop=radio_cli -k` is a backstop).

Both surfaces (knob + HTTP) mutate state through the single `Dispatcher`, which
broadcasts every change to all SSE clients (server-authoritative convergence).
A multi-second `scan()` runs on the `RadioCli` subprocess seam, so it never blocks
rotary input or other SSE clients.

This is the one module that knows every concrete adapter: it builds `RadioCli`
(the `Board`), `JsonSettingsStore`, `Broadcaster` and `EvdevEventSource` and
hands them to the core, which only knows the `ports` Protocols.

This module is the only place that touches the Linux-only `EvdevEventSource`; the
event loop runs on the Pi (verified by the Phase-5 manual rotary smoke).
"""

import asyncio
import json
import logging
import os
from pathlib import Path

import uvicorn

from sunflower_radio.application.dispatch import Dispatcher
from sunflower_radio.application.ports import Board
from sunflower_radio.domain.state import RadioState, Settings
from sunflower_radio.infrastructure.inbound.api import create_app
from sunflower_radio.infrastructure.inbound.events import EvdevEventSource
from sunflower_radio.infrastructure.outbound.broadcaster import Broadcaster
from sunflower_radio.infrastructure.outbound.radio_cli import RadioCli, parse_stations
from sunflower_radio.infrastructure.outbound.settings import JsonSettingsStore

# The stable symlink confirmed in Phase 1 (→ radio_cli_v3.2.1); a single
# hardcoded default, overridable for dev/test via RADIO_CLI_PATH.
DEFAULT_RADIO_CLI_PATH = "/usr/local/sbin/radio_cli"

# The exported Next.js UI (Phase 7) is served from `/` by the same process.
# Default to the repo's web/out; the Phase-9 install rewrite overrides it on the Pi.
DEFAULT_STATIC_DIR = Path(__file__).resolve().parents[2] / "web" / "out"

# LAN-only appliance bound to all interfaces; port 80 needs root (the service runs
# as root, Phase 9). Dev overrides both via env.
DEFAULT_HOST = "0.0.0.0"  # noqa: S104 — LAN appliance, never port-forwarded
DEFAULT_PORT = 80

# The cached full-scan output (written by a Rescan / `radio_cli -b D -u -k`); the
# live station list is parsed from here on startup, reconciled against the
# persisted selection. Absent on a never-scanned Pi → boot the no-stations state.
DEFAULT_STATIONS_PATH = Path.home() / "stations.json"

logger = logging.getLogger("sunflower_radio")


def resolve_radio_cli_path() -> str:
    """RADIO_CLI_PATH env override → the stable default constant."""
    return os.environ.get("RADIO_CLI_PATH", DEFAULT_RADIO_CLI_PATH)


def resolve_static_dir() -> Path:
    """SUNFLOWER_STATIC_DIR env override → the default web/out (may be absent)."""
    return Path(os.environ.get("SUNFLOWER_STATIC_DIR", str(DEFAULT_STATIC_DIR)))


def resolve_port() -> int:
    """SUNFLOWER_PORT env override → the default port 80 (root-only)."""
    return int(os.environ.get("SUNFLOWER_PORT", str(DEFAULT_PORT)))


def _load_stations(path: Path) -> RadioState:
    """Parse the cached station list, tolerating an absent/empty file."""
    if not path.exists():
        logger.warning("no station cache at %s — booting the no-stations state", path)
        return RadioState(stations=[])
    state = RadioState(stations=parse_stations(json.loads(path.read_text())))
    logger.info("loaded %d stations from %s", len(state.stations), path)
    return state


async def _startup(state: RadioState, board: Board, settings: Settings) -> None:
    """Boot the board and apply the restored, reconciled state before tuning."""
    state.volume = settings.volume
    state.reconcile(settings.selection)
    if state.advisory is not None:
        logger.warning("reconcile advisory: %s", state.advisory)
    logger.info("booting board; restoring volume %d%% (raw %d)", state.volume, state.raw_volume)
    await board.boot()
    await board.set_volume(state.raw_volume)
    station = state.current_station
    if station is not None:
        logger.info("tuning to #%d %s", station.id, station.name)
        await board.tune(station)


async def _shutdown(dispatcher: Dispatcher, board: Board) -> None:
    """Persist the current selection + volume, then silence the board."""
    logger.info("shutting down: saving settings and stopping board")
    dispatcher.save_settings()
    await board.shutdown()


async def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    board = RadioCli(path=resolve_radio_cli_path(), scan_dir=DEFAULT_STATIONS_PATH.parent)
    store = JsonSettingsStore()
    settings = store.load()
    state = _load_stations(DEFAULT_STATIONS_PATH)

    await _startup(state, board, settings)

    broadcaster = Broadcaster()
    dispatcher = Dispatcher(
        state=state,
        board=board,
        publisher=broadcaster,
        settings_store=store,
        restored=settings,
    )
    app = create_app(
        state=state,
        dispatcher=dispatcher,
        feed=broadcaster,
        static_dir=resolve_static_dir(),
    )
    config = uvicorn.Config(app, host=DEFAULT_HOST, port=resolve_port(), log_level="info")
    server = uvicorn.Server(config)

    # uvicorn owns SIGTERM/SIGINT: it flips should_exit and serve() returns; our
    # graceful board shutdown + settings save then runs in the finally. The
    # systemd ExecStop=radio_cli -k is a backstop if that path is ever skipped.
    logger.info("ready — rotary + HTTP/SSE on port %d", config.port)
    rotary = asyncio.create_task(dispatcher.run(EvdevEventSource()))
    poll = asyncio.create_task(dispatcher.poll_signal_loop())
    try:
        await server.serve()
    finally:
        rotary.cancel()
        poll.cancel()
        await _shutdown(dispatcher, board)


if __name__ == "__main__":
    asyncio.run(main())
