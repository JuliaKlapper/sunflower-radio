"""Unit tests for the dispatch layer (event → state mutation → RadioCli call).

Drives a scripted `FakeEventSource` through the `Dispatcher` wired to a REAL
`RadioCli` over the committed `fake_radio_cli` binary (the Phase-4 seam), then
asserts on the argv the board actually received — proving the whole vertical
(events → mode toggle → state → RadioCli → subprocess) end to end. A turn in
VOLUME mode emits `-l`; the button toggles to TUNER mode; a turn there emits the
`-c/-e/-f/-p` tune for the wrapped-around station.
"""

import json
import time
from collections.abc import Callable, Sequence
from pathlib import Path

import pytest

from sunflower_radio.dispatch import Dispatcher
from sunflower_radio.events import ButtonEvent, Event, FakeEventSource, RotaryEvent
from sunflower_radio.radio_cli import RadioCli
from sunflower_radio.state import RadioState
from sunflower_radio.stations import Station, parse_stations

FIXTURES = Path(__file__).parent / "fixtures"
FAKE = FIXTURES / "fake_radio_cli"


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
    cli = RadioCli(path=str(FAKE), scan_dir=log.parent)
    dispatcher = Dispatcher(
        state=state,
        radio_cli=cli,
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
    assert calls == [["-c", "20", "-e", "200", "-f", "3", "-p"]]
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
    assert calls == [["-c", "20", "-e", "200", "-f", "3", "-p"]]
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
    assert calls == [["-c", "20", "-e", "200", "-f", "3", "-p"]]
    assert state.station_index == 1
