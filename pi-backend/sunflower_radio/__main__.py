"""Composition root for the sunflower-radio service: build the objects, wire them, run.

This is the one module that knows every concrete adapter. It builds `RadioCli`
(the `Board`), `JsonSettingsStore`, `Broadcaster` and `EvdevEventSource`, hands
them to the core, which only knows the `ports` Protocols, and runs the knob loop,
the signal poll and the FastAPI/SSE server in one `asyncio` process.

It holds no radio logic: restoring volume + station, reconciling and
booting the board is `Dispatcher.start()`; saving and silencing the board on
SIGTERM/SIGINT is `Dispatcher.stop()` (the systemd `ExecStop=radio_cli -k` is
a backstop). Only the env/path policy for the concrete adapters lives here.

This module is the only place that touches the Linux-only `EvdevEventSource`.
"""

import asyncio
import logging
import os
from pathlib import Path

import uvicorn

from sunflower_radio.application.dispatch import Dispatcher
from sunflower_radio.domain.state import RadioState
from sunflower_radio.infrastructure.inbound.api import create_app
from sunflower_radio.infrastructure.inbound.events import EvdevEventSource
from sunflower_radio.infrastructure.outbound.broadcaster import Broadcaster
from sunflower_radio.infrastructure.outbound.radio_cli import RadioCli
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


async def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    board = RadioCli(
        path=resolve_radio_cli_path(),
        scan_dir=DEFAULT_STATIONS_PATH.parent,
        stations_path=DEFAULT_STATIONS_PATH,
    )
    broadcaster = Broadcaster()
    state = RadioState(stations=[])
    dispatcher = Dispatcher(
        state=state,
        board=board,
        publisher=broadcaster,
        settings_store=JsonSettingsStore(),
    )
    app = create_app(
        state=state,
        dispatcher=dispatcher,
        feed=broadcaster,
        static_dir=resolve_static_dir(),
    )
    config = uvicorn.Config(app, host=DEFAULT_HOST, port=resolve_port(), log_level="info")
    server = uvicorn.Server(config)

    await dispatcher.start()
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
        await dispatcher.stop()


if __name__ == "__main__":
    asyncio.run(main())
