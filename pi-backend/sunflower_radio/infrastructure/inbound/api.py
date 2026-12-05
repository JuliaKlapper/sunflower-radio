"""The FastAPI HTTP + SSE layer.

`create_app` wires the routes over an already-composed `RadioState` + `Dispatcher`
+ `SnapshotFeed` (the composition root in `__main__` owns the hardware/event loop).
Keeping hardware out of `create_app` lets the integration tests drive the whole
app via `TestClient` against the fake `radio_cli` with no board and no lifespan.

Endpoint map — all unversioned under `/api`:

    GET  /api/state     current {volume, station, advisory} snapshot
    GET  /api/stations  the station list, each row {id, name, quality} (cheap, no scan)
    POST /api/volume    {volume:0-100} → echoes the full state
    POST /api/station   {id}           → echoes the full state
    POST /api/scan      full ensemble rescan → reconcile → echoes the full state
    GET  /api/events    long-lived SSE stream: `version` (the served UI build, from
                        its version.json) once on connect, `stations` (the list, as
                        above) on connect and whenever it changes, `state` snapshots

Commands echo the full state object so there is one shape of truth shared by
`GET /api/state` and every SSE `state` event. Errors are the structured
`{error:{code,message}}` model with standard status codes; the UI branches on the
stable `code`. `StaticFiles` is mounted at `/` to serve the exported web UI
from the same origin/port, tolerating an absent build in dev.
"""

import asyncio
import json
import logging
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from sse_starlette.sse import EventSourceResponse
from starlette.datastructures import MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from sunflower_radio.application.dispatch import Dispatcher, RadioBusy, StationNotFound
from sunflower_radio.application.ports import BoardError, SnapshotFeed
from sunflower_radio.domain.state import RadioState

logger = logging.getLogger("sunflower_radio")


class VolumeCommand(BaseModel):
    """`POST /api/volume` body. Out-of-range is a 400 via the validation handler."""

    volume: int = Field(ge=0, le=100)


class StationCommand(BaseModel):
    """`POST /api/station` body (the positional wire id)."""

    id: int


_IMMUTABLE = "public, max-age=31536000, immutable"


class CacheControl:
    """Tell browsers how long they may reuse a response without asking the Pi.

    With no header, iOS WebKit guessed a lifetime and kept an old UI after an
    update. Next.js chunk names change with their content, so a found chunk is
    cached forever; everything else (the HTML pages, the API) is revalidated on
    every load. A header a route sets itself (the SSE stream) is left alone.
    """

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        chunk = scope["path"].startswith("/_next/static/")

        async def send_with_cache_control(message: Message) -> None:
            if message["type"] == "http.response.start":
                found = message["status"] == 200
                value = _IMMUTABLE if chunk and found else "no-cache"
                MutableHeaders(scope=message).setdefault("cache-control", value)
            await send(message)

        await self.app(scope, receive, send_with_cache_control)


def _served_build(static_dir: Path | None) -> dict[str, Any] | None:
    """The `version.json` the web build writes next to the UI it exports, or None.

    Read on every stream open, so it always names the files served right now. A
    file without a non-empty `build` id is ignored: the client could never match it.
    """
    if static_dir is None:
        return None
    try:
        build = json.loads((static_dir / "version.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(build, dict) or not isinstance(build.get("build"), str):
        return None
    return build if build["build"] else None


def _error(status_code: int, code: str, message: str) -> JSONResponse:
    """The structured `{error:{code,message}}` response model."""
    return JSONResponse(
        status_code=status_code, content={"error": {"code": code, "message": message}}
    )


def _station_rows(state: RadioState) -> list[dict[str, Any]]:
    """The station list on the wire: `GET /api/stations` and the SSE `stations` event."""
    return [
        {"id": s.id, "name": s.name, "quality": {"fic": s.fic, "rssi": s.rssi, "valid": s.valid}}
        for s in state.stations
    ]


def create_app(
    state: RadioState,
    dispatcher: Dispatcher,
    feed: SnapshotFeed,
    static_dir: Path | None = None,
) -> FastAPI:
    """Build the FastAPI app over an already-composed state/dispatcher/feed."""
    app = FastAPI(title="sunflower-radio", docs_url=None, redoc_url=None)
    app.add_middleware(CacheControl)

    @app.exception_handler(RequestValidationError)
    async def _on_validation_error(_: Request, exc: RequestValidationError) -> JSONResponse:
        # FastAPI's default is 422; the wire contract specifies 400 for bad input.
        return _error(400, "bad_request", str(exc.errors()))

    @app.exception_handler(StationNotFound)
    async def _on_station_not_found(_: Request, exc: StationNotFound) -> JSONResponse:
        return _error(404, "station_not_found", str(exc))

    @app.exception_handler(RadioBusy)
    async def _on_radio_busy(_: Request, exc: RadioBusy) -> JSONResponse:
        return _error(409, "radio_busy", str(exc))

    @app.exception_handler(BoardError)
    async def _on_radio_error(_: Request, exc: BoardError) -> JSONResponse:
        logger.error("radio_cli error: %s", exc)
        return _error(503, "radio_unavailable", str(exc))

    @app.get("/api/state")
    async def get_state() -> dict[str, Any]:
        return state.snapshot()

    @app.get("/api/stations")
    async def get_stations() -> list[dict[str, Any]]:
        return _station_rows(state)

    @app.post("/api/volume")
    async def post_volume(command: VolumeCommand) -> dict[str, Any]:
        return await dispatcher.set_volume(command.volume)

    @app.post("/api/station")
    async def post_station(command: StationCommand) -> dict[str, Any]:
        return await dispatcher.set_station(command.id)

    @app.post("/api/scan")
    async def post_scan() -> dict[str, Any]:
        return await dispatcher.scan()

    @app.get("/api/events")
    async def get_events(request: Request) -> EventSourceResponse:
        return EventSourceResponse(_event_stream(request))

    async def _event_stream(request: Request) -> AsyncIterator[dict[str, str]]:
        subscription = feed.subscribe()
        try:
            # Send the list and the current state immediately so a fresh client
            # converges at once (also the resync path after EventSource reconnects).
            # The list goes again only when a scan replaced it, always before the
            # state that selects from it.
            # Off the event loop: an SD-card read must not stall the knob or the poll.
            build = await asyncio.to_thread(_served_build, static_dir)
            if build is not None:
                yield {"event": "version", "data": json.dumps(build)}
            sent_stations = state.stations
            yield {"event": "stations", "data": json.dumps(_station_rows(state))}
            yield {"event": "state", "data": json.dumps(state.snapshot())}
            while True:
                snapshot = await subscription.get()
                if state.stations is not sent_stations:
                    sent_stations = state.stations
                    yield {"event": "stations", "data": json.dumps(_station_rows(state))}
                yield {"event": "state", "data": json.dumps(snapshot)}
        finally:
            subscription.close()

    # Mount the exported UI last so every /api/* route is matched first;
    # tolerate a missing build in dev (the web app is scaffolded in Phase 7).
    if static_dir is not None and static_dir.is_dir():
        app.mount("/", StaticFiles(directory=static_dir, html=True), name="static")
    else:
        logger.info("no static UI at %s — serving the API only", static_dir)

    return app
