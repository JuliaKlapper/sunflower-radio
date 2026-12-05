"""Integration tests for the FastAPI layer (Phase 6).

Drives the real app via FastAPI's TestClient wired to a real Dispatcher +
Broadcaster over the committed `fake_radio_cli` binary (the Phase-4 seam), so the
whole vertical (HTTP → dispatch → RadioCli → subprocess → broadcast) is exercised
end to end. Asserts each endpoint returns the frozen wire shape, that bad
input is a structured `400`, and that an unknown station id is a structured `404`
with the stable `station_not_found` code.
"""

import asyncio
import json
from collections.abc import Awaitable, Callable, MutableMapping
from pathlib import Path
from typing import Any

import pytest
from starlette.testclient import TestClient

from sunflower_radio.application.dispatch import Dispatcher
from sunflower_radio.domain.state import RadioState
from sunflower_radio.domain.stations import Station
from sunflower_radio.infrastructure.inbound.api import create_app
from sunflower_radio.infrastructure.outbound.broadcaster import Broadcaster
from sunflower_radio.infrastructure.outbound.radio_cli import RadioCli

FIXTURES = Path(__file__).parent / "fixtures"
FAKE = FIXTURES / "fake_radio_cli"


def make_state() -> RadioState:
    state = RadioState(
        stations=[
            Station(id=0, name="BR Klassik", srvid=100, compid=10, tune_idx=1),
            Station(id=1, name="Bayern 3", srvid=200, compid=20, tune_idx=3),
        ]
    )
    state.volume = 25
    return state


def _board(tmp_path: Path) -> RadioCli:
    # tmp_path, never the home dir: a scan makes the fake write ensemblescan__.json there.
    return RadioCli(path=str(FAKE), scan_dir=tmp_path, stations_path=tmp_path / "stations.json")


@pytest.fixture
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    monkeypatch.setenv("FAKE_RADIO_CLI_LOG", str(tmp_path / "argv.log"))
    state = make_state()
    broadcaster = Broadcaster()
    dispatcher = Dispatcher(state=state, board=_board(tmp_path), publisher=broadcaster)
    app = create_app(state=state, dispatcher=dispatcher, feed=broadcaster)
    return TestClient(app)


def test_get_state_returns_the_wire_shape(client: TestClient) -> None:
    body = client.get("/api/state").json()
    assert body == {
        "volume": 25,
        "station": {"id": 0, "name": "BR Klassik"},
        "advisory": None,
        "signal": None,
        "stationText": None,
        "recentTexts": [],
    }


def test_get_stations_includes_quality(client: TestClient) -> None:
    body = client.get("/api/stations").json()
    assert body == [
        {"id": 0, "name": "BR Klassik", "quality": {"fic": 0, "rssi": 0, "valid": True}},
        {"id": 1, "name": "Bayern 3", "quality": {"fic": 0, "rssi": 0, "valid": True}},
    ]


def test_post_volume_echoes_full_state(client: TestClient) -> None:
    resp = client.post("/api/volume", json={"volume": 50})
    assert resp.status_code == 200
    assert resp.json() == {
        "volume": 50,
        "station": {"id": 0, "name": "BR Klassik"},
        "advisory": None,
        "signal": None,
        "stationText": None,
        "recentTexts": [],
    }


def test_post_volume_rejects_out_of_range_with_structured_400(client: TestClient) -> None:
    resp = client.post("/api/volume", json={"volume": 999})
    assert resp.status_code == 400
    assert resp.json()["error"]["code"] == "bad_request"


def test_post_station_echoes_full_state_and_tunes(client: TestClient) -> None:
    resp = client.post("/api/station", json={"id": 1})
    assert resp.status_code == 200
    assert resp.json()["station"] == {"id": 1, "name": "Bayern 3"}


def test_post_station_unknown_id_is_structured_404(client: TestClient) -> None:
    resp = client.post("/api/station", json={"id": 99})
    assert resp.status_code == 404
    body = resp.json()
    assert body["error"]["code"] == "station_not_found"
    assert "99" in body["error"]["message"]


def test_post_scan_reloads_the_station_list(client: TestClient) -> None:
    # The fake replays the real 41-ensemble capture; after a scan the list is the
    # parsed real stations, not the two hand-authored fixtures.
    resp = client.post("/api/scan")
    assert resp.status_code == 200
    stations = client.get("/api/stations").json()
    assert len(stations) > 2


def test_post_scan_with_unreadable_result_is_503_and_retunes(
    client: TestClient, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # radio_cli exits 0 but its scan file is garbage: 503 (not 500), and the board,
    # rebooted by the scan, is retuned to the playing station so audio comes back.
    broken = tmp_path / "broken_scan.json"
    broken.write_bytes(b"{ensembleList")
    monkeypatch.setenv("FAKE_RADIO_CLI_SCAN", str(broken))
    resp = client.post("/api/scan")
    assert resp.status_code == 503
    assert resp.json()["error"]["code"] == "radio_unavailable"
    calls = (tmp_path / "argv.log").read_text().splitlines()
    assert calls[:2] == ["-b D -u", "-c 10 -e 100 -f 1 -p"]


def test_post_scan_concurrent_returns_409(client: TestClient) -> None:
    """A second /api/scan while one is already running returns 409 radio_busy."""
    from unittest.mock import AsyncMock, patch

    from sunflower_radio.application.dispatch import RadioBusy

    with patch(
        "sunflower_radio.application.dispatch.Dispatcher.scan",
        new_callable=AsyncMock,
        side_effect=RadioBusy("scan already in progress"),
    ):
        resp = client.post("/api/scan")

    assert resp.status_code == 409
    body = resp.json()
    assert body["error"]["code"] == "radio_busy"


async def _sse_events(
    app: Any, count: int, after_connect: Callable[[], Awaitable[object]] | None = None
) -> list[tuple[str, Any]]:
    """Read the first `count` SSE events of `GET /api/events` as (event, data) pairs.

    The endpoint holds the connection open forever (and HTTP test clients
    buffer/deadlock on that), so drive the ASGI app directly and signal disconnect
    once enough events arrived. `after_connect` runs once the first event is sent.
    """
    scope: MutableMapping[str, Any] = {
        "type": "http",
        "method": "GET",
        "path": "/api/events",
        "headers": [],
        "query_string": b"",
    }
    events: list[tuple[str, Any]] = []
    started: list[MutableMapping[str, Any]] = []
    disconnect = asyncio.Event()
    connected = asyncio.Event()

    async def receive() -> MutableMapping[str, Any]:
        await disconnect.wait()
        return {"type": "http.disconnect"}

    async def send(message: MutableMapping[str, Any]) -> None:
        if message["type"] == "http.response.start":
            started.append(message)
        if message["type"] != "http.response.body" or not message.get("body"):
            return
        for block in message["body"].decode().replace("\r\n", "\n").split("\n\n"):
            fields = dict(line.split(": ", 1) for line in block.splitlines() if ": " in line)
            if "event" in fields:
                events.append((fields["event"], json.loads(fields["data"])))
        connected.set()
        if len(events) >= count:
            disconnect.set()

    async def drive() -> None:
        await connected.wait()
        if after_connect is not None:
            await after_connect()

    await asyncio.wait_for(asyncio.gather(app(scope, receive, send), drive()), timeout=10)
    assert started[0]["status"] == 200
    assert (b"content-type", b"text/event-stream") in [
        (k, v.split(b";")[0].strip()) for k, v in started[0]["headers"]
    ]
    return events[:count]


async def test_events_stream_opens_with_the_station_list_then_the_state(tmp_path: Path) -> None:
    # A fresh client converges at once: the list first, so the selection that
    # follows always has its station in the list.
    state = make_state()
    broadcaster = Broadcaster()
    dispatcher = Dispatcher(state=state, board=_board(tmp_path), publisher=broadcaster)
    app = create_app(state=state, dispatcher=dispatcher, feed=broadcaster)

    events = await _sse_events(app, 2)

    assert events[0] == (
        "stations",
        [
            {"id": 0, "name": "BR Klassik", "quality": {"fic": 0, "rssi": 0, "valid": True}},
            {"id": 1, "name": "Bayern 3", "quality": {"fic": 0, "rssi": 0, "valid": True}},
        ],
    )
    assert events[1] == (
        "state",
        {
            "volume": 25,
            "station": {"id": 0, "name": "BR Klassik"},
            "advisory": None,
            "signal": None,
            "stationText": None,
            "recentTexts": [],
        },
    )


async def test_events_stream_sends_the_new_station_list_after_a_scan(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # A scan from any surface (knob, this or another browser) changes the list;
    # every open stream gets it before the state that selects from it.
    monkeypatch.setenv("FAKE_RADIO_CLI_LOG", str(tmp_path / "argv.log"))
    state = make_state()
    broadcaster = Broadcaster()
    dispatcher = Dispatcher(state=state, board=_board(tmp_path), publisher=broadcaster)
    app = create_app(state=state, dispatcher=dispatcher, feed=broadcaster)

    events = await _sse_events(app, 4, after_connect=dispatcher.scan)

    assert [name for name, _ in events] == ["stations", "state", "stations", "state"]
    rescanned = events[2][1]
    assert len(rescanned) > 2
    assert [row["name"] for row in rescanned] == [s.name for s in state.stations]


async def test_events_stream_does_not_resend_an_unchanged_station_list(tmp_path: Path) -> None:
    state = make_state()
    broadcaster = Broadcaster()
    dispatcher = Dispatcher(state=state, board=_board(tmp_path), publisher=broadcaster)
    app = create_app(state=state, dispatcher=dispatcher, feed=broadcaster)

    events = await _sse_events(app, 3, after_connect=lambda: dispatcher.set_volume(40))

    assert [name for name, _ in events] == ["stations", "state", "state"]
    assert events[2][1]["volume"] == 40


async def test_events_stream_opens_with_the_served_ui_build(tmp_path: Path) -> None:
    # The browser compares this build with the one it runs: a mismatch means its
    # page is an old copy from the cache.
    ui = tmp_path / "ui"
    ui.mkdir()
    (ui / "version.json").write_text('{"build": "lq3x9k", "version": "1.0.0 · a1b2c3d"}')
    state = make_state()
    broadcaster = Broadcaster()
    dispatcher = Dispatcher(state=state, board=_board(tmp_path), publisher=broadcaster)
    app = create_app(state=state, dispatcher=dispatcher, feed=broadcaster, static_dir=ui)

    events = await _sse_events(app, 3)

    assert events[0] == ("version", {"build": "lq3x9k", "version": "1.0.0 · a1b2c3d"})
    assert [name for name, _ in events[1:]] == ["stations", "state"]


@pytest.mark.parametrize(
    "content",
    ["not json", '["a list"]', '{"version": "1.0.0"}', '{"build": "", "version": "1.0.0"}'],
)
async def test_events_stream_skips_the_version_when_the_ui_has_none(
    tmp_path: Path, content: str
) -> None:
    # Without a usable build id the client could never match it: a notice for good.
    ui = tmp_path / "ui"
    ui.mkdir()
    (ui / "version.json").write_text(content)
    state = make_state()
    broadcaster = Broadcaster()
    dispatcher = Dispatcher(state=state, board=_board(tmp_path), publisher=broadcaster)
    app = create_app(state=state, dispatcher=dispatcher, feed=broadcaster, static_dir=ui)

    events = await _sse_events(app, 2)

    assert [name for name, _ in events] == ["stations", "state"]


@pytest.fixture
def ui_client(tmp_path: Path) -> TestClient:
    ui = tmp_path / "ui"
    (ui / "_next" / "static" / "chunks").mkdir(parents=True)
    (ui / "index.html").write_text("<html></html>")
    (ui / "_next" / "static" / "chunks" / "app-1a2b.js").write_text("// chunk")
    state = make_state()
    broadcaster = Broadcaster()
    dispatcher = Dispatcher(state=state, board=_board(tmp_path), publisher=broadcaster)
    app = create_app(state=state, dispatcher=dispatcher, feed=broadcaster, static_dir=ui)
    return TestClient(app)


def test_ui_page_is_revalidated_on_every_load(ui_client: TestClient) -> None:
    # Without a Cache-Control header, iOS WebKit kept serving an old UI after an update.
    response = ui_client.get("/")
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-cache"


def test_hashed_next_chunks_are_cached_forever(ui_client: TestClient) -> None:
    response = ui_client.get("/_next/static/chunks/app-1a2b.js")
    assert response.status_code == 200
    assert response.headers["cache-control"] == "public, max-age=31536000, immutable"


def test_missing_next_chunk_is_not_cached_forever(ui_client: TestClient) -> None:
    response = ui_client.get("/_next/static/chunks/gone.js")
    assert response.status_code == 404
    assert response.headers["cache-control"] == "no-cache"


def test_api_responses_are_revalidated(ui_client: TestClient) -> None:
    response = ui_client.get("/api/state")
    assert response.headers["cache-control"] == "no-cache"
