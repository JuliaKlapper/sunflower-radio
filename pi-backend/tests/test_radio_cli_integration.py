"""Integration test for the RadioCli seam against the committed fake binary.

This is the ONE test that exercises the real subprocess path: it
constructs RadioCli over `tests/fixtures/fake_radio_cli` and asserts on the argv
the wrapper actually handed the binary — exact flags, exact order, and crucially
NO stray `sudo` (the bug the legacy file shipped). The fake records argv to a log
file; the assertions read that log.
"""

import asyncio
import json
import os
import time
from dataclasses import dataclass
from pathlib import Path

import pytest

from sunflower_radio.application.ports import BoardError
from sunflower_radio.domain.stations import Station
from sunflower_radio.infrastructure.outbound.radio_cli import RadioCli, parse_stations

FIXTURES = Path(__file__).parent / "fixtures"
FAKE = FIXTURES / "fake_radio_cli"


@dataclass
class Harness:
    """A RadioCli wired to the fake binary plus the argv log it writes to."""

    cli: RadioCli
    log: Path

    def calls(self) -> list[list[str]]:
        """The argv of each invocation recorded so far, in order."""
        if not self.log.exists():
            return []
        return [line.split() for line in self.log.read_text().splitlines()]


@pytest.fixture
def harness(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Harness:
    log = tmp_path / "argv.log"
    monkeypatch.setenv("FAKE_RADIO_CLI_LOG", str(log))
    # scan_dir = tmp_path: the fake writes ensemblescan__.json there (its cwd),
    # and scan() reads it back from the same dir.
    cli = RadioCli(path=str(FAKE), scan_dir=tmp_path, stations_path=tmp_path / "stations.json")
    return Harness(cli=cli, log=log)


def _station(compid: int, srvid: int, tune_idx: int) -> Station:
    return Station(id=0, name="X", srvid=srvid, compid=compid, tune_idx=tune_idx)


async def test_boot_passes_dab_analog_flags(harness: Harness) -> None:
    await harness.cli.boot()
    assert harness.calls() == [["-b", "D", "-o", "0"]]


async def test_shutdown_passes_kill_flag(harness: Harness) -> None:
    await harness.cli.shutdown()
    assert harness.calls() == [["-k"]]


async def test_set_volume_passes_raw_level(harness: Harness) -> None:
    await harness.cli.set_volume(63)
    assert harness.calls() == [["-l", "63"]]


async def test_tune_passes_component_service_index(harness: Harness) -> None:
    await harness.cli.tune(_station(compid=49186, srvid=3771797692, tune_idx=2))
    assert harness.calls() == [["-c", "49186", "-e", "3771797692", "-f", "2", "-p"]]


async def test_no_invocation_is_prefixed_with_sudo(harness: Harness) -> None:
    await harness.cli.boot()
    await harness.cli.shutdown()
    await harness.cli.set_volume(10)
    await harness.cli.tune(_station(compid=1, srvid=2, tune_idx=3))
    assert all("sudo" not in call for call in harness.calls())


async def test_scan_passes_full_ensemble_flags_and_returns_file_stations(
    harness: Harness,
) -> None:
    # radio_cli writes the scan to ensemblescan__.json (not stdout) and the `-k`
    # that aborts the scan is dropped.
    result = await harness.cli.scan()
    assert harness.calls() == [["-b", "D", "-u"]]
    dabinfo = json.loads((FIXTURES / "ensemble_scan.json").read_text())
    assert result.stations == parse_stations(dabinfo)
    assert result.ensembles == len(dabinfo["ensembleList"])
    assert len(result.valid_fics) == sum(
        1 for e in dabinfo["ensembleList"] if e["DigradStatus"]["valid"]
    )


async def test_digrad_and_text_argv(harness: Harness) -> None:
    # The live-read seams: exact flags, and the parsed/decoded results from the
    # committed digrad_status.txt / station_text.txt fixtures.
    signal = await harness.cli.read_signal()
    text = await harness.cli.station_text()
    assert harness.calls() == [["-d", "-j"], ["-D", "-z", "5"]]
    assert signal == {"fic": 63, "rssi": 50, "valid": True}
    # The escaped EBU Latin bytes decode to umlauts; banner lines are filtered out.
    assert text == "Fachkräfte: Interview Martin Schütz"


async def test_invalid_signal_reports_fic_zero(
    harness: Harness, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # An invalid ensemble's FIC_quality is noise: the wire signal forces it to 0.
    capture = tmp_path / "digrad_invalid.txt"
    capture.write_text(
        (FIXTURES / "digrad_status.txt").read_text().replace('"valid": 1', '"valid": 0')
    )
    monkeypatch.setenv("FAKE_RADIO_CLI_DIGRAD", str(capture))
    assert await harness.cli.read_signal() == {"fic": 0, "rssi": 50, "valid": False}


async def test_nonzero_exit_is_surfaced(harness: Harness, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("FAKE_RADIO_CLI_RC", "7")
    with pytest.raises(BoardError):
        await harness.cli.boot()


def test_saved_stations_parses_the_cached_scan(tmp_path: Path) -> None:
    cache = tmp_path / "stations.json"
    cache.write_text((FIXTURES / "ensemble_scan.json").read_text())
    cli = RadioCli(path=str(FAKE), scan_dir=tmp_path, stations_path=cache)
    expected = parse_stations(json.loads(cache.read_text()))
    assert expected
    assert cli.saved_stations() == expected


def test_saved_stations_is_empty_without_a_cache(tmp_path: Path) -> None:
    cli = RadioCli(path=str(FAKE), scan_dir=tmp_path, stations_path=tmp_path / "missing.json")
    assert cli.saved_stations() == []


def _ebu_capture(path: Path) -> Path:
    """The committed scan capture with "Dlf" relabelled in raw EBU Latin bytes.

    radio_cli writes labels as EBU Latin, not UTF-8: 0xD7 is "Ö", so the real
    board's "Radio KÖ" is the bytes `Radio K\\xd7` (strict UTF-8 cannot decode it).
    """
    raw = (FIXTURES / "ensemble_scan.json").read_bytes()
    path.write_bytes(raw.replace(b'"Label": "Dlf             "', b'"Label": "Radio K\xd7"', 1))
    return path


async def test_scan_decodes_ebu_latin_labels(
    harness: Harness, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("FAKE_RADIO_CLI_SCAN", str(_ebu_capture(tmp_path / "ebu_scan.json")))
    result = await harness.cli.scan()
    assert "Radio KÖ" in [station.name for station in result.stations]


def test_saved_stations_decodes_ebu_latin_labels(tmp_path: Path) -> None:
    cache = _ebu_capture(tmp_path / "stations.json")
    cli = RadioCli(path=str(FAKE), scan_dir=tmp_path, stations_path=cache)
    assert "Radio KÖ" in [station.name for station in cli.saved_stations()]


# A capture that is not JSON, JSON missing the keys the parse needs, and no file at all.
_BROKEN_CAPTURES = {
    "not-json": b"{ensembleList",
    "missing-keys": b'{"ensembleList": [{"DigradStatus": {"valid": 1}}]}',
}


@pytest.mark.parametrize("capture", [*_BROKEN_CAPTURES, "none"])
async def test_unreadable_scan_result_is_a_board_error(
    harness: Harness, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capture: str
) -> None:
    scan = "none"
    if capture != "none":
        scan = str(tmp_path / "broken_scan.json")
        Path(scan).write_bytes(_BROKEN_CAPTURES[capture])
    monkeypatch.setenv("FAKE_RADIO_CLI_SCAN", scan)
    with pytest.raises(BoardError):
        await harness.cli.scan()


@pytest.mark.parametrize("capture", list(_BROKEN_CAPTURES))
def test_unreadable_saved_stations_is_a_board_error(tmp_path: Path, capture: str) -> None:
    cache = tmp_path / "stations.json"
    cache.write_bytes(_BROKEN_CAPTURES[capture])
    cli = RadioCli(path=str(FAKE), scan_dir=tmp_path, stations_path=cache)
    with pytest.raises(BoardError):
        cli.saved_stations()


# ------------------------------------------------------- slow station text
def _wait_for_pid(pidfile: Path) -> int:
    """The pid the fake wrote once it started (it is written before any sleep)."""
    deadline = time.monotonic() + 5
    while not pidfile.exists() or not pidfile.read_text():
        assert time.monotonic() < deadline, "fake radio_cli never started"
        time.sleep(0.01)
    return int(pidfile.read_text())


def _is_gone(pid: int) -> bool:
    """True once the process has exited AND been reaped (a zombie still answers kill 0)."""
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return True
    return False


async def test_station_text_past_its_limit_is_killed_and_returns_none(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # The real board's `-D` once took 18.5 s despite `-z 5`; the board lock must
    # never be held that long, so the read is cut off and reads as "no text".
    pidfile = tmp_path / "pid"
    monkeypatch.setenv("FAKE_RADIO_CLI_PIDFILE", str(pidfile))
    monkeypatch.setenv("FAKE_RADIO_CLI_TEXT_SLEEP", "30")
    cli = RadioCli(
        path=str(FAKE),
        scan_dir=tmp_path,
        stations_path=tmp_path / "stations.json",
        text_timeout=0.5,
    )
    started = time.monotonic()
    assert await cli.station_text() is None
    assert time.monotonic() - started < 5
    assert _is_gone(_wait_for_pid(pidfile))


async def test_cancelled_station_text_kills_and_reaps_the_process(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # A knob turn aborts the read by cancelling it: no orphan may keep the board busy.
    pidfile = tmp_path / "pid"
    monkeypatch.setenv("FAKE_RADIO_CLI_PIDFILE", str(pidfile))
    monkeypatch.setenv("FAKE_RADIO_CLI_TEXT_SLEEP", "30")
    cli = RadioCli(path=str(FAKE), scan_dir=tmp_path, stations_path=tmp_path / "stations.json")
    read = asyncio.create_task(cli.station_text())
    pid = await asyncio.to_thread(_wait_for_pid, pidfile)
    read.cancel()
    with pytest.raises(asyncio.CancelledError):
        await read
    assert _is_gone(pid)
