"""Unit tests for RadioState — the pure state core above the seams.

Covers: the 0-100 wire volume → 0-63 hardware conversion, volume
clamping, station wraparound, the snapshot wire shape, and the
selection-reconciliation helper (ServId → Label → fallback-to-index-0 + advisory)
including the empty-list / station-gone edge cases that must never crash.
"""

from datetime import UTC, datetime, timedelta

import pytest

from sunflower_radio.dispatch import Dispatcher
from sunflower_radio.state import RadioState, Selection
from sunflower_radio.stations import Station


def make_stations() -> list[Station]:
    return [
        Station(id=0, name="BR Klassik", srvid=100, compid=10, tune_idx=1),
        Station(id=1, name="Bayern 3", srvid=200, compid=20, tune_idx=1),
        Station(id=2, name="Deutschlandfunk", srvid=300, compid=30, tune_idx=2),
    ]


# --- volume conversion + clamp ------------------------------------------------


@pytest.mark.parametrize(
    ("pct", "raw"),
    [(0, 0), (100, 63), (50, 32), (1, 1), (49, 31), (75, 47), (25, 16)],
)
def test_wire_volume_converts_to_hardware_raw(pct: int, raw: int) -> None:
    state = RadioState(stations=make_stations())
    state.volume = pct
    assert state.raw_volume == raw


def test_step_volume_clamps_to_0_and_100() -> None:
    state = RadioState(stations=make_stations())
    state.volume = 0
    state.step_volume(-1)
    assert state.volume == 0
    state.volume = 100
    state.step_volume(1)
    assert state.volume == 100


def test_step_volume_moves_by_one_percent_per_detent() -> None:
    state = RadioState(stations=make_stations())
    state.volume = 50
    state.step_volume(1)
    assert state.volume == 51
    state.step_volume(-1)
    assert state.volume == 50


# --- station wraparound -------------------------------------------------------


def test_step_station_wraps_at_both_ends() -> None:
    state = RadioState(stations=make_stations())
    state.station_index = 2
    state.step_station(1)
    assert state.station_index == 0  # wrap forward
    state.step_station(-1)
    assert state.station_index == 2  # wrap backward


def test_step_station_is_a_noop_on_an_empty_list() -> None:
    state = RadioState(stations=[])
    state.step_station(1)  # must not raise (no idx % 0)
    assert state.current_station is None


# --- snapshot wire shape ------------------------------------------------------


def test_snapshot_shape_with_a_selection() -> None:
    state = RadioState(stations=make_stations())
    state.volume = 50
    state.station_index = 1
    assert state.snapshot() == {
        "volume": 50,
        "station": {"id": 1, "name": "Bayern 3"},
        "advisory": None,
        "signal": None,
        "stationText": None,
        "recentTexts": [],
    }


def test_snapshot_station_is_null_when_no_stations() -> None:
    state = RadioState(stations=[])
    state.reconcile(None)  # the realistic startup path sets the "no stations" advisory
    snap = state.snapshot()
    assert snap["station"] is None
    assert snap["advisory"] is not None  # "no stations — rescan"


def test_snapshot_includes_signal_and_text() -> None:
    state = RadioState(stations=make_stations())
    # A fresh snapshot carries the additive live fields as null.
    fresh = state.snapshot()
    assert fresh["signal"] is None
    assert fresh["stationText"] is None
    assert fresh["recentTexts"] == []
    # Set values surface on the snapshot; FIC is forced to 0 when valid is 0.
    state.signal = Dispatcher._signal_from_digrad({"valid": 0, "FIC_quality": 42, "rssi": 51})
    state.station_text = "The Weeknd – Blinding Lights"
    snap = state.snapshot()
    assert snap["signal"] == {"fic": 0, "rssi": 51, "valid": False}
    assert snap["stationText"] == "The Weeknd – Blinding Lights"


T0 = datetime(2026, 11, 13, 14, 5, tzinfo=UTC)


def at(minutes: int) -> datetime:
    return T0 + timedelta(minutes=minutes)


def test_recent_texts_exclude_current_and_are_newest_first() -> None:
    state = RadioState(stations=make_stations())
    state.set_station_text("A", at(0))
    state.set_station_text("B", at(1))
    state.set_station_text("C", at(2))
    assert [r["text"] for r in state.snapshot()["recentTexts"]] == ["B", "A"]


def test_recent_text_reappearing_moves_to_top_with_its_latest_time() -> None:
    state = RadioState(stations=make_stations())
    for i, t in enumerate(["Song", "Slogan", "Song", "Slogan", "Next"]):
        state.set_station_text(t, at(i))
    recent = state.snapshot()["recentTexts"]
    assert [r["text"] for r in recent] == ["Slogan", "Song"]
    assert recent[0]["at"] == at(3).isoformat(timespec="seconds")
    assert recent[1]["at"] == at(2).isoformat(timespec="seconds")


def test_recent_texts_cap_at_five_and_ignore_none() -> None:
    state = RadioState(stations=make_stations())
    for i in range(8):
        state.set_station_text(f"T{i}", at(i))
    state.set_station_text(None, at(20))  # past the grace period: no current text
    assert [r["text"] for r in state.snapshot()["recentTexts"]] == ["T7", "T6", "T5", "T4", "T3"]


def test_empty_text_read_keeps_the_last_text_for_a_while() -> None:
    # The board's -D read is flaky (~1 in 3 returns only the banner) and stations
    # pause between texts: a short gap must not hide the card or demote the song.
    state = RadioState(stations=make_stations())
    state.set_station_text("Sailor - A Glass Of Champagne", at(0))
    state.set_station_text(None, at(2))
    assert state.snapshot()["stationText"] == "Sailor - A Glass Of Champagne"
    assert state.snapshot()["recentTexts"] == []


def test_text_clears_after_three_minutes_without_any_text() -> None:
    state = RadioState(stations=make_stations())
    state.set_station_text("Song", at(0))
    state.set_station_text(None, at(3))
    assert state.snapshot()["stationText"] is None
    assert [r["text"] for r in state.snapshot()["recentTexts"]] == ["Song"]


def test_a_fresh_text_restarts_the_grace_period() -> None:
    state = RadioState(stations=make_stations())
    state.set_station_text("Song", at(0))
    state.set_station_text("Song", at(2))
    state.set_station_text(None, at(4))
    assert state.snapshot()["stationText"] == "Song"


def test_clear_recent_texts() -> None:
    state = RadioState(stations=make_stations())
    state.set_station_text("A", at(0))
    state.set_station_text("B", at(1))
    state.clear_recent_texts()
    assert state.snapshot()["recentTexts"] == []


# --- reconciliation -------------------------------------------------------


def test_reconcile_matches_by_servid_first() -> None:
    state = RadioState(stations=make_stations())
    # ServId 300 == Deutschlandfunk (index 2); Label deliberately stale/wrong
    state.reconcile(Selection(srvid=300, label="Some Old Name"))
    assert state.station_index == 2
    assert state.advisory is None


def test_reconcile_falls_through_to_label_when_servid_changed() -> None:
    state = RadioState(stations=make_stations())
    # broadcaster renumbered the ServId, but the Label still matches index 1
    state.reconcile(Selection(srvid=99999, label="Bayern 3"))
    assert state.station_index == 1
    assert state.advisory is None


def test_reconcile_falls_back_to_index_0_with_advisory_when_station_gone() -> None:
    state = RadioState(stations=make_stations())
    state.reconcile(Selection(srvid=99999, label="Vanished Station"))
    assert state.station_index == 0
    assert state.advisory is not None  # "previous station unavailable / rescan"


def test_reconcile_on_empty_list_does_not_crash_and_advises() -> None:
    state = RadioState(stations=[])
    state.reconcile(Selection(srvid=100, label="BR Klassik"))
    assert state.current_station is None
    assert state.advisory is not None


def test_reconcile_with_no_persisted_selection_defaults_to_index_0_quietly() -> None:
    state = RadioState(stations=make_stations())
    state.reconcile(None)
    assert state.station_index == 0
    assert state.advisory is None  # a fresh boot is not an error condition
