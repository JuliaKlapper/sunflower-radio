"""Unit tests for the dispatch layer (event → state mutation → Board call).

Drives a scripted `FakeEventSource` through the `Dispatcher` wired to a REAL
`RadioCli` over the committed `fake_radio_cli` binary (the Phase-4 seam), then
asserts on the argv the board actually received — proving the whole vertical
(events → mode toggle → state → RadioCli → subprocess) end to end. A turn in
VOLUME mode emits `-l`; the button toggles to TUNER mode; a turn there emits the
`-c/-e/-f/-p` tune for the wrapped-around station.

The other tests plug in-memory fakes into the ports (`StubBoard`, `MemoryStore`):
they satisfy the Protocols structurally, so no fake inherits a real adapter.
"""

import asyncio
import json
import time
from collections.abc import AsyncIterator, Callable, Sequence
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from sunflower_radio.application.dispatch import DEGRADE_DEBOUNCE_SECONDS, Dispatcher
from sunflower_radio.application.ports import (
    BoardError,
    ButtonEvent,
    Event,
    RotaryEvent,
    ScanResult,
    Signal,
    Snapshot,
)
from sunflower_radio.domain.state import RadioState, Selection, Settings
from sunflower_radio.domain.stations import Station
from sunflower_radio.infrastructure.inbound.events import FakeEventSource
from sunflower_radio.infrastructure.outbound.broadcaster import Broadcaster
from sunflower_radio.infrastructure.outbound.radio_cli import RadioCli, parse_stations

FIXTURES = Path(__file__).parent / "fixtures"
FAKE = FIXTURES / "fake_radio_cli"


def _signal(fic: int, *, rssi: int = 50) -> Signal:
    """A live signal for scripting the stub board."""
    return {"fic": fic, "rssi": rssi, "valid": True}


class StubBoard:
    """Implements `ports.Board` in memory: records call names, returns scripted signal/text."""

    def __init__(
        self,
        signal_sequence: Sequence[Signal] | None = None,
        text_sequence: Sequence[str | None] | None = None,
        saved: Sequence[Station] | None = None,
    ) -> None:
        self.calls: list[str] = []
        self._saved = list(saved or [])
        self._signals = list(signal_sequence or [])
        self._text = list(text_sequence or [])

    async def boot(self) -> None:
        self.calls.append("boot")

    async def shutdown(self) -> None:
        self.calls.append("shutdown")

    async def tune(self, station: Station) -> None:
        self.calls.append("tune")

    async def set_volume(self, raw_0_63: int) -> None:
        self.calls.append("volume")

    async def scan(self) -> ScanResult:
        self.calls.append("scan")
        return ScanResult(stations=[], ensembles=0, valid_fics=[])

    async def read_signal(self) -> Signal:
        self.calls.append("signal")
        return self._signals.pop(0) if self._signals else _signal(100)

    async def station_text(self) -> str | None:
        self.calls.append("text")
        return self._text.pop(0) if self._text else "Song"

    def saved_stations(self) -> list[Station]:
        return list(self._saved)


class MemoryStore:
    """Implements `ports.SettingsStore` in memory; `fail=True` simulates a full card."""

    def __init__(self, fail: bool = False) -> None:
        self.saved: Settings | None = None
        self._fail = fail

    def load(self) -> Settings:
        return self.saved or Settings()

    def save(self, settings: Settings) -> None:
        if self._fail:
            raise OSError("No space left on device")
        self.saved = settings


def fake_clock(times: Sequence[float]) -> Callable[[], float]:
    """A monotonic-clock stand-in returning the scripted values in order."""
    it = iter(times)
    return lambda: next(it)


def make_state() -> RadioState:
    state = RadioState(
        stations=[
            Station(id=0, name="BR Klassik", srvid=100, compid=10, tune_idx=1),
            Station(id=1, name="Bayern 3", srvid=200, compid=20, tune_idx=3),
        ]
    )
    state.volume = 50
    state.station_index = 0
    return state


async def run_dispatch(
    state: RadioState,
    log: Path,
    monkeypatch: pytest.MonkeyPatch,
    script: Sequence[Event],
    clock: Callable[[], float] | None = None,
) -> list[list[str]]:
    monkeypatch.setenv("FAKE_RADIO_CLI_LOG", str(log))
    # scan_dir = the log's dir (tmp_path): the fake writes ensemblescan__.json
    # there and scan() reads it back from the same dir.
    cli = RadioCli(path=str(FAKE), scan_dir=log.parent, stations_path=log.parent / "stations.json")
    dispatcher = Dispatcher(
        state=state,
        board=cli,
        clock=clock if clock is not None else time.monotonic,
    )
    await dispatcher.run(FakeEventSource(script))
    if not log.exists():
        return []
    return [line.split() for line in log.read_text().splitlines()]


async def test_turn_in_volume_mode_sets_volume(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    state = make_state()
    calls = await run_dispatch(state, tmp_path / "log", monkeypatch, [RotaryEvent(direction=1)])
    # 50 → 51 percent → round(51*63/100) = 32 raw
    assert calls == [["-l", "32"]]
    assert state.volume == 51


async def test_button_toggles_into_tuner_mode_then_turn_tunes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    state = make_state()
    script: list[Event] = [
        ButtonEvent(pressed=True),  # press-down: ignored
        ButtonEvent(pressed=False),  # release: toggle → TUNER mode
        RotaryEvent(direction=1),  # advance station 0 → 1 (Bayern 3) and tune
    ]
    calls = await run_dispatch(state, tmp_path / "log", monkeypatch, script)
    # A tune now also reads the resulting signal (headless-safe FIC log).
    assert calls == [["-c", "20", "-e", "200", "-f", "3", "-p"], ["-d", "-j"]]
    assert state.station_index == 1


async def test_second_button_press_returns_to_volume_mode(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    state = make_state()
    script: list[Event] = [
        ButtonEvent(pressed=False),  # → TUNER
        ButtonEvent(pressed=False),  # → back to VOLUME
        RotaryEvent(direction=-1),  # volume down: 50 → 49 → round(49*63/100)=31
    ]
    calls = await run_dispatch(state, tmp_path / "log", monkeypatch, script)
    assert calls == [["-l", "31"]]
    assert state.volume == 49


async def test_long_press_triggers_scan(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    state = make_state()
    script: list[Event] = [ButtonEvent(pressed=True), ButtonEvent(pressed=False)]
    # clock: 0.0 at press-down, 2.0 at release → held 2.0s ≥ LONG_PRESS_SECONDS.
    calls = await run_dispatch(
        state, tmp_path / "log", monkeypatch, script, clock=fake_clock([0.0, 2.0])
    )
    assert ["-b", "D", "-u"] in calls  # the full-ensemble scan ran
    # the list was reparsed + reconciled from the scan capture (not the 2 seeds)
    expected = parse_stations(json.loads((FIXTURES / "ensemble_scan.json").read_text()))
    assert [s.name for s in state.stations] == [s.name for s in expected]


async def test_scan_logs_ensemble_summary(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    state = make_state()
    script: list[Event] = [ButtonEvent(pressed=True), ButtonEvent(pressed=False)]
    with caplog.at_level("INFO", logger="sunflower_radio"):
        await run_dispatch(
            state, tmp_path / "log", monkeypatch, script, clock=fake_clock([0.0, 2.0])
        )

    dabinfo = json.loads((FIXTURES / "ensemble_scan.json").read_text())
    ensembles = dabinfo["ensembleList"]
    valids = [e for e in ensembles if e["DigradStatus"]["valid"]]
    expected = (
        f"scan: {len(ensembles)} ensembles, {len(valids)} valid, "
        f"{len(parse_stations(dabinfo))} audio services"
    )
    assert expected in caplog.text


async def test_short_press_toggles_mode(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    state = make_state()
    script: list[Event] = [
        ButtonEvent(pressed=True),
        ButtonEvent(pressed=False),  # held 0.3s < threshold → toggle to TUNER
        RotaryEvent(direction=1),  # acts on the toggled mode: tunes 0 → 1 (Bayern 3)
    ]
    calls = await run_dispatch(
        state, tmp_path / "log", monkeypatch, script, clock=fake_clock([0.0, 0.3])
    )
    assert ["-b", "D", "-u"] not in calls  # no scan on a short press
    assert calls == [["-c", "20", "-e", "200", "-f", "3", "-p"], ["-d", "-j"]]
    assert state.station_index == 1


async def test_long_press_scan_error_keeps_loop_alive(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # The fake board exits non-zero on every call, so each scan subprocess fails.
    monkeypatch.setenv("FAKE_RADIO_CLI_RC", "7")
    state = make_state()
    script: list[Event] = [
        ButtonEvent(pressed=True),
        ButtonEvent(pressed=False),  # long press #1 → scan() raises, must be swallowed
        ButtonEvent(pressed=True),
        ButtonEvent(pressed=False),  # long press #2 → only reached if the loop survived
    ]
    # Must NOT raise even though both scan subprocesses exited non-zero; the second
    # scan attempt (a second "-b D -u") proves the loop kept consuming events.
    calls = await run_dispatch(
        state, tmp_path / "log", monkeypatch, script, clock=fake_clock([0.0, 2.0, 3.0, 5.0])
    )
    assert calls.count(["-b", "D", "-u"]) == 2


async def test_release_without_press_toggles_mode(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    state = make_state()
    script: list[Event] = [
        ButtonEvent(pressed=False),  # lone release, no prior down → treat as short press
        RotaryEvent(direction=1),  # toggled to TUNER, so this tunes rather than sets volume
    ]
    calls = await run_dispatch(state, tmp_path / "log", monkeypatch, script)
    assert ["-b", "D", "-u"] not in calls  # a stray release never scans
    assert calls == [["-c", "20", "-e", "200", "-f", "3", "-p"], ["-d", "-j"]]
    assert state.station_index == 1


# --- Phase 2: live signal poll, on-tune logging, degrade-WARN, serialization ---


async def test_poll_gated_on_subscribers() -> None:
    state = make_state()
    cli = StubBoard(signal_sequence=[_signal(80)])
    broadcaster = Broadcaster()
    dispatcher = Dispatcher(state=state, board=cli, publisher=broadcaster)

    # No subscribers: the poll touches nothing (gate-per-tick).
    await dispatcher.poll_once(text_due=False)
    assert cli.calls == []
    assert state.signal is None

    # One subscriber: the poll reads the live signal, sets it, and broadcasts.
    slot = broadcaster.subscribe()
    await dispatcher.poll_once(text_due=False)
    assert "signal" in cli.calls
    assert state.signal == {"fic": 80, "rssi": 50, "valid": True}
    assert slot.has_pending  # a snapshot was fanned out


async def _dispatcher_with_two_texts() -> tuple[Dispatcher, RadioState]:
    state = make_state()
    cli = StubBoard(text_sequence=["A", "B"])
    broadcaster = Broadcaster()
    broadcaster.subscribe()
    ticks = iter(range(100))
    t0 = datetime(2026, 11, 13, 14, 5, tzinfo=UTC)
    dispatcher = Dispatcher(
        state=state,
        board=cli,
        publisher=broadcaster,
        wall_clock=lambda: t0 + timedelta(minutes=next(ticks)),
    )
    await dispatcher.poll_once(text_due=True)
    await dispatcher.poll_once(text_due=True)
    assert [r["text"] for r in state.snapshot()["recentTexts"]] == ["A"]
    return dispatcher, state


async def test_poll_records_recent_texts() -> None:
    _, state = await _dispatcher_with_two_texts()
    assert state.snapshot()["recentTexts"][0]["at"] == "2026-11-13T14:05:00+00:00"


async def test_tune_clears_recent_texts() -> None:
    dispatcher, _ = await _dispatcher_with_two_texts()
    snap = await dispatcher.set_station(1)
    assert snap["recentTexts"] == []
    assert snap["stationText"] is None


async def test_scan_clears_recent_texts() -> None:
    dispatcher, _ = await _dispatcher_with_two_texts()
    snap = await dispatcher.scan()
    assert snap["recentTexts"] == []
    # The stub's scan finds no stations, so nothing is tuned: the old text must go too.
    assert snap["station"] is None
    assert snap["stationText"] is None


async def test_failed_scan_keeps_recent_texts() -> None:
    class FailingScanBoard(StubBoard):
        async def scan(self) -> ScanResult:
            raise BoardError("board error")

    state = make_state()
    broadcaster = Broadcaster()
    broadcaster.subscribe()
    dispatcher = Dispatcher(
        state=state, board=FailingScanBoard(text_sequence=["A", "B"]), publisher=broadcaster
    )
    await dispatcher.poll_once(text_due=True)
    await dispatcher.poll_once(text_due=True)
    with pytest.raises(BoardError):
        await dispatcher.scan()
    snap = state.snapshot()
    assert [r["text"] for r in snap["recentTexts"]] == ["A"]
    assert snap["stationText"] == "B"


async def test_failed_scan_retunes_the_playing_station() -> None:
    # The scan reboots the board, so a failed scan must retune or the radio stays silent.
    class FailingScanBoard(StubBoard):
        async def scan(self) -> ScanResult:
            self.calls.append("scan")
            raise BoardError("unreadable scan result")

    board = FailingScanBoard()
    dispatcher = Dispatcher(state=make_state(), board=board)
    with pytest.raises(BoardError):
        await dispatcher.scan()
    assert board.calls == ["scan", "tune", "signal"]


async def test_failed_retune_still_reports_the_scan_error() -> None:
    class FailingBoard(StubBoard):
        async def scan(self) -> ScanResult:
            raise BoardError("unreadable scan result")

        async def tune(self, station: Station) -> None:
            raise BoardError("board still rebooting")

    dispatcher = Dispatcher(state=make_state(), board=FailingBoard())
    with pytest.raises(BoardError, match="unreadable scan result"):
        await dispatcher.scan()


async def test_poll_refreshes_text_on_beat() -> None:
    state = make_state()
    cli = StubBoard(text_sequence=["Song A", "Song B"])
    broadcaster = Broadcaster()
    broadcaster.subscribe()
    dispatcher = Dispatcher(state=state, board=cli, publisher=broadcaster)

    # Off-beat: no station-text read.
    await dispatcher.poll_once(text_due=False)
    assert cli.calls.count("text") == 0

    # On-beat: text is read once.
    await dispatcher.poll_once(text_due=True)
    assert cli.calls.count("text") == 1

    # A tune marks text dirty → the NEXT poll refreshes it off-beat…
    await dispatcher.set_station(1)
    await dispatcher.poll_once(text_due=False)
    assert cli.calls.count("text") == 2
    # …then the dirty flag is cleared, so a further off-beat poll skips text.
    await dispatcher.poll_once(text_due=False)
    assert cli.calls.count("text") == 2


async def test_tune_logs_signal_headless(caplog: pytest.LogCaptureFixture) -> None:
    state = make_state()
    cli = StubBoard(signal_sequence=[_signal(63, rssi=50)])
    # No broadcaster == headless (no web client): the tune must still log signal.
    dispatcher = Dispatcher(state=state, board=cli)
    with caplog.at_level("INFO", logger="sunflower_radio"):
        await dispatcher.set_station(0)
    assert "signal" in cli.calls
    assert "tune → #0 BR Klassik · FIC 63 rssi 50 valid=1" in caplog.text


async def test_poll_logs_text_changes_only(caplog: pytest.LogCaptureFixture) -> None:
    state = make_state()
    reads = ["A", "A", None, None, "B", None, None, None, None]
    cli = StubBoard(text_sequence=reads)
    broadcaster = Broadcaster()
    broadcaster.subscribe()
    ticks = iter(range(100))
    t0 = datetime(2026, 11, 13, 14, 5, tzinfo=UTC)
    dispatcher = Dispatcher(
        state=state,
        board=cli,
        publisher=broadcaster,
        wall_clock=lambda: t0 + timedelta(minutes=next(ticks)),
    )
    with caplog.at_level("INFO", logger="sunflower_radio"):
        for _ in reads:
            await dispatcher.poll_once(text_due=True)
    lines = [r.getMessage() for r in caplog.records if r.getMessage().startswith("text")]
    assert lines == [
        "text → A",
        "text read empty — keeping last text (grace)",
        "text → B",
        "text read empty — keeping last text (grace)",
        "text cleared — empty past the grace period",
    ]


async def test_degrade_warn_debounced(caplog: pytest.LogCaptureFixture) -> None:
    state = make_state()
    # fic: healthy, brief dip, recover, then a sustained drop past the debounce.
    cli = StubBoard(signal_sequence=[_signal(f) for f in (63, 10, 63, 10, 10, 10)])
    broadcaster = Broadcaster()
    broadcaster.subscribe()
    times = iter([0.0, 3.0, 6.0, 20.0, 35.0, 40.0])
    dispatcher = Dispatcher(
        state=state, board=cli, publisher=broadcaster, clock=lambda: next(times)
    )

    with caplog.at_level("WARNING", logger="sunflower_radio"):
        # Brief dip (t=3→6, under DEGRADE_DEBOUNCE_SECONDS) then recover: no WARN.
        for _ in range(3):
            await dispatcher.poll_once(text_due=False)
        assert "signal degraded" not in caplog.text

        # Sustained drop crossing the debounce (t=20→35): exactly one WARN.
        for _ in range(2):
            await dispatcher.poll_once(text_due=False)
        assert caplog.text.count("signal degraded") == 1
        assert "signal degraded: BR Klassik FIC 63→10" in caplog.text

        # Still low → no repeat WARN for the same episode.
        await dispatcher.poll_once(text_due=False)
        assert caplog.text.count("signal degraded") == 1

    assert DEGRADE_DEBOUNCE_SECONDS == 10.0  # the debounce the timings above assume


class _SerializingBoard(StubBoard):
    """A stub whose board ops yield mid-call so a lock breach shows as overlap."""

    def __init__(self) -> None:
        super().__init__()
        self.active = 0
        self.max_concurrent = 0

    async def _op(self) -> None:
        self.active += 1
        self.max_concurrent = max(self.max_concurrent, self.active)
        await asyncio.sleep(0)  # yield: an unserialized caller could interleave here
        self.active -= 1

    async def tune(self, station: Station) -> None:
        await self._op()

    async def read_signal(self) -> Signal:
        await self._op()
        return _signal(50)

    async def station_text(self) -> str | None:
        await self._op()
        return "Song"


async def test_board_calls_serialized() -> None:
    state = make_state()
    cli = _SerializingBoard()
    broadcaster = Broadcaster()
    broadcaster.subscribe()
    dispatcher = Dispatcher(state=state, board=cli, publisher=broadcaster)

    # A poll (signal + text) racing a tune (tune + signal): the board lock must
    # keep at most one board op in flight at any instant.
    await asyncio.gather(
        dispatcher.poll_once(text_due=True),
        dispatcher.set_station(1),
    )
    assert cli.max_concurrent == 1


# ------------------------------------------------------------- persistence
async def test_station_change_is_saved_at_once() -> None:
    store = MemoryStore()
    dispatcher = Dispatcher(state=make_state(), board=StubBoard(), settings_store=store)
    await dispatcher.set_station(1)
    assert store.saved == Settings(volume=50, selection=Selection(200, "Bayern 3"))


async def test_volume_change_is_saved_once_the_knob_settles() -> None:
    store = MemoryStore()
    dispatcher = Dispatcher(
        state=make_state(), board=StubBoard(), settings_store=store, save_delay=0.05
    )
    await dispatcher.set_volume(30)
    await dispatcher.handle(RotaryEvent(direction=1))  # knob starts in volume mode
    assert store.saved is None  # no write per detent
    await asyncio.sleep(0.1)
    assert store.load().volume == 31


async def test_save_settings_writes_a_pending_volume_now() -> None:
    # Shutdown flushes a volume change that is still waiting for the knob to settle.
    store = MemoryStore()
    dispatcher = Dispatcher(
        state=make_state(), board=StubBoard(), settings_store=store, save_delay=60
    )
    await dispatcher.set_volume(30)
    dispatcher.save_settings()
    assert store.load().volume == 30


async def test_no_station_keeps_the_remembered_one() -> None:
    # A missing station cache or an empty rescan must not wipe the saved station.
    store = MemoryStore()
    store.saved = Settings(volume=50, selection=Selection(200, "Bayern 3"))
    dispatcher = Dispatcher(state=RadioState(stations=[]), board=StubBoard(), settings_store=store)
    await dispatcher.start()  # no saved station list
    await dispatcher.set_volume(30)
    dispatcher.save_settings()
    assert store.saved == Settings(volume=30, selection=Selection(200, "Bayern 3"))


async def test_knob_tune_is_saved() -> None:
    store = MemoryStore()
    dispatcher = Dispatcher(state=make_state(), board=StubBoard(), settings_store=store)
    await dispatcher.handle(ButtonEvent(pressed=True))
    await dispatcher.handle(ButtonEvent(pressed=False))  # short press → tuner mode
    await dispatcher.handle(RotaryEvent(direction=1))
    assert store.load().selection == Selection(200, "Bayern 3")


async def test_a_failed_save_does_not_break_tuning() -> None:
    store = MemoryStore(fail=True)
    dispatcher = Dispatcher(state=make_state(), board=StubBoard(), settings_store=store)
    snap = await dispatcher.set_station(1)
    assert snap["station"]["name"] == "Bayern 3"
    assert store.saved is None


# ------------------------------------------------------------- start / stop
async def test_start_restores_volume_and_station_then_tunes() -> None:
    stations = make_state().stations
    store = MemoryStore()
    store.saved = Settings(volume=40, selection=Selection.of(stations[1]))
    board = StubBoard(saved=stations)
    state = RadioState(stations=[])
    dispatcher = Dispatcher(state=state, board=board, settings_store=store)

    await dispatcher.start()

    assert state.volume == 40
    assert state.current_station == stations[1]
    assert board.calls == ["boot", "volume", "tune"]


async def test_start_without_saved_stations_boots_but_does_not_tune() -> None:
    board = StubBoard()
    state = RadioState(stations=[])
    dispatcher = Dispatcher(state=state, board=board, settings_store=MemoryStore())

    await dispatcher.start()

    assert board.calls == ["boot", "volume"]
    assert state.advisory is not None


async def test_stop_saves_settings_then_silences_the_board() -> None:
    store = MemoryStore()
    board = StubBoard()
    dispatcher = Dispatcher(state=make_state(), board=board, settings_store=store, save_delay=60)
    await dispatcher.set_volume(30)

    await dispatcher.stop()

    assert store.load().volume == 30
    assert board.calls[-1] == "shutdown"


# ------------------------------------------------- knob coalescing + priority
class QueueSource:
    """Implements `ports.EventSource` as a live knob: tests push clicks while it runs."""

    def __init__(self) -> None:
        self._queue: asyncio.Queue[Event | None] = asyncio.Queue()

    def push(self, *events: Event) -> None:
        for event in events:
            self._queue.put_nowait(event)

    def close(self) -> None:
        self._queue.put_nowait(None)

    async def events(self) -> AsyncIterator[Event]:
        while (event := await self._queue.get()) is not None:
            yield event


class RecordingBoard(StubBoard):
    """Records board calls with their arguments into a log shared with `RecordingPublisher`."""

    def __init__(self, log: list[tuple[str, object]]) -> None:
        super().__init__()
        self.log = log
        # While cleared, `set_volume` blocks: a slow board call the knob piles up behind.
        self.volume_gate = asyncio.Event()
        self.volume_gate.set()
        # While cleared, `station_text` hangs like the Pi's 18 s `-D` read.
        self.text_gate = asyncio.Event()
        self.text_gate.set()
        self.text_started = asyncio.Event()
        self.text_aborted = False

    async def set_volume(self, raw_0_63: int) -> None:
        self.log.append(("volume", raw_0_63))
        await self.volume_gate.wait()

    async def tune(self, station: Station) -> None:
        self.log.append(("tune", station.id))

    async def station_text(self) -> str | None:
        self.log.append(("text", None))
        self.text_started.set()
        try:
            await self.text_gate.wait()
        except asyncio.CancelledError:
            self.text_aborted = True
            raise
        return "Song"

    def calls_named(self, name: str) -> list[object]:
        return [arg for call, arg in self.log if call == name]


class RecordingPublisher:
    """Implements `ports.Publisher`: logs the selected station id of every broadcast."""

    def __init__(self, log: list[tuple[str, object]]) -> None:
        self.log = log
        self.subscriber_count = 1

    async def publish(self, snapshot: Snapshot) -> None:
        station = snapshot["station"]
        self.log.append(("publish", None if station is None else station["id"]))


def make_three_station_state() -> RadioState:
    state = make_state()
    state.stations.append(Station(id=2, name="Dlf", srvid=300, compid=30, tune_idx=5))
    return state


def recording_dispatcher(
    state: RadioState | None = None, tune_delay: float = 0.0
) -> tuple[Dispatcher, RecordingBoard, list[tuple[str, object]]]:
    log: list[tuple[str, object]] = []
    board = RecordingBoard(log)
    dispatcher = Dispatcher(
        state=state or make_three_station_state(),
        board=board,
        publisher=RecordingPublisher(log),
        tune_delay=tune_delay,
    )
    return dispatcher, board, log


async def until(condition: Callable[[], bool], timeout: float = 2.0) -> None:
    """Yield to the loop until `condition` holds (fails the test after `timeout`)."""
    async with asyncio.timeout(timeout):
        while not condition():
            await asyncio.sleep(0.005)


def raw(volume: int) -> int:
    return round(volume * 63 / 100)


async def test_queued_volume_clicks_set_the_volume_once() -> None:
    dispatcher, board, _ = recording_dispatcher()
    await dispatcher.run(FakeEventSource([RotaryEvent(direction=1)] * 5))
    assert board.calls_named("volume") == [raw(55)]


async def test_clicks_behind_a_slow_volume_call_coalesce() -> None:
    # The Pi symptom: clicks pile up behind a slow board call and drain one by one.
    dispatcher, board, _ = recording_dispatcher()
    board.volume_gate.clear()
    source = QueueSource()
    run = asyncio.create_task(dispatcher.run(source))
    source.push(RotaryEvent(direction=1))
    await until(lambda: board.calls_named("volume") == [raw(51)])
    source.push(*[RotaryEvent(direction=1)] * 4)
    await asyncio.sleep(0.02)
    board.volume_gate.set()
    source.close()
    await run
    assert board.calls_named("volume") == [raw(51), raw(55)]


async def test_queued_tuner_clicks_tune_the_final_station_once() -> None:
    dispatcher, board, log = recording_dispatcher()
    script: list[Event] = [ButtonEvent(pressed=False), *[RotaryEvent(direction=1)] * 4]
    await dispatcher.run(FakeEventSource(script))
    # 0 → 4 clicks on three stations wraps to station 1; the selection is
    # broadcast before the (single) tune.
    assert board.calls_named("tune") == [1]
    assert log.index(("publish", 1)) < log.index(("tune", 1))


async def test_tuner_waits_for_the_knob_to_rest_before_tuning() -> None:
    dispatcher, board, log = recording_dispatcher(tune_delay=0.3)
    source = QueueSource()
    run = asyncio.create_task(dispatcher.run(source))
    source.push(ButtonEvent(pressed=False), RotaryEvent(direction=1))
    await until(lambda: ("publish", 1) in log)  # the UI follows at once…
    await asyncio.sleep(0.1)
    source.push(RotaryEvent(direction=1))
    await until(lambda: ("publish", 2) in log)
    assert board.calls_named("tune") == []  # …but nothing is tuned while turning
    await until(lambda: board.calls_named("tune") == [2])
    source.close()
    await run
    assert board.calls_named("tune") == [2]


async def test_a_button_press_splits_queued_clicks() -> None:
    dispatcher, board, log = recording_dispatcher()
    script: list[Event] = [
        RotaryEvent(direction=1),
        RotaryEvent(direction=1),  # volume 50 → 52
        ButtonEvent(pressed=False),  # → TUNER
        RotaryEvent(direction=1),
        RotaryEvent(direction=1),  # station 0 → 2
        ButtonEvent(pressed=False),  # → VOLUME: the pending tune happens first
        RotaryEvent(direction=-1),  # volume 52 → 51
    ]
    await dispatcher.run(FakeEventSource(script))
    calls = [entry for entry in log if entry[0] in ("volume", "tune")]
    assert calls == [("volume", raw(52)), ("tune", 2), ("volume", raw(51))]


async def test_an_http_tune_makes_the_pending_knob_tune_redundant() -> None:
    dispatcher, board, _ = recording_dispatcher(tune_delay=0.2)
    source = QueueSource()
    run = asyncio.create_task(dispatcher.run(source))
    source.push(ButtonEvent(pressed=False), RotaryEvent(direction=1))
    await asyncio.sleep(0.05)
    await dispatcher.set_station(1)  # the UI picks the station the knob points at
    await asyncio.sleep(0.3)
    source.close()
    await run
    assert board.calls_named("tune") == [1]


async def _poll_stuck_in_text_read(
    dispatcher: Dispatcher, board: RecordingBoard
) -> asyncio.Task[None]:
    board.text_gate.clear()
    poll = asyncio.create_task(dispatcher.poll_once(text_due=True))
    await until(board.text_started.is_set)
    return poll


async def test_a_knob_click_aborts_the_text_read() -> None:
    dispatcher, board, _ = recording_dispatcher()
    poll = await _poll_stuck_in_text_read(dispatcher, board)
    async with asyncio.timeout(1):
        await dispatcher.run(FakeEventSource([RotaryEvent(direction=1)]))
        await poll
    assert board.calls_named("volume") == [raw(51)]
    assert board.text_aborted


@pytest.mark.parametrize("command", ["volume", "station"])
async def test_an_http_command_aborts_the_text_read(command: str) -> None:
    dispatcher, board, _ = recording_dispatcher()
    poll = await _poll_stuck_in_text_read(dispatcher, board)
    async with asyncio.timeout(1):
        if command == "volume":
            await dispatcher.set_volume(20)
        else:
            await dispatcher.set_station(2)
        await poll
    assert board.text_aborted


async def test_an_aborted_text_read_keeps_the_text_and_retries() -> None:
    state = make_three_station_state()
    dispatcher, board, _ = recording_dispatcher(state)
    state.station_text = "Old song"
    poll = await _poll_stuck_in_text_read(dispatcher, board)
    async with asyncio.timeout(1):
        await dispatcher.set_volume(20)
        await poll
    assert state.station_text == "Old song"
    board.text_gate.set()
    await dispatcher.poll_once(text_due=False)  # off-beat, but the read is still owed
    assert board.calls_named("text") == [None, None]
    assert state.station_text == "Song"


async def test_a_waiting_command_skips_the_text_read() -> None:
    # A command that arrives during the signal read must not wait for a text
    # read that has not even started yet.
    dispatcher, board, _ = recording_dispatcher()
    board.text_gate.clear()
    poll = asyncio.create_task(dispatcher.poll_once(text_due=True))
    command = asyncio.create_task(dispatcher.set_volume(20))
    async with asyncio.timeout(1):
        await asyncio.gather(poll, command)
    assert board.calls_named("text") == []


async def test_a_scan_does_not_abort_the_text_read() -> None:
    dispatcher, board, _ = recording_dispatcher()
    poll = await _poll_stuck_in_text_read(dispatcher, board)
    scan = asyncio.create_task(dispatcher.scan())
    await asyncio.sleep(0.05)
    assert not board.text_aborted
    board.text_gate.set()
    await asyncio.gather(poll, scan)
    assert not board.text_aborted
