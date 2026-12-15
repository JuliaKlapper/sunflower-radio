"""RadioCli — the `Board` adapter over the proprietary `radio_cli` board.

A faithful translator: each method maps to one `radio_cli` invocation with the
exact flags the board expects, run via `asyncio.create_subprocess_exec` so a
multi-second `scan()` never blocks the rotary loop or any SSE client. The ctor
takes the binary `path` (pure DI) so tests can point it at the fake.

Volume is spoken in the board's native raw 0-63 range; the 0-100→0-63
conversion lives above this seam in RadioState. No `sudo` is ever prepended —
that was the legacy bug.

It is also the anti-corruption layer: board JSON, banners and EBU Latin bytes
become core types (`Station`, `ScanResult`, `Signal`) here, and a non-zero exit
becomes `BoardError`, so nothing above this file knows the board's formats.
"""

import asyncio
import json
import re
from pathlib import Path
from typing import Any, cast

from sunflower_radio.application.ports import BoardError, ScanResult, Signal
from sunflower_radio.domain.stations import Station

# radio_cli v3.2.1 writes the full-scan result to this fixed filename in its
# working directory (the --usage text claims "full_scan.json", but the shipped
# binary actually uses this name). The JSON is NOT printed to stdout.
_SCAN_FILENAME = "ensemblescan__.json"

# `-z <sec>`: how long `station_text()` waits for fresh now-playing text before
# giving up (the soak test saw ~1-in-3 `-D` calls stall ~4 s and return the
# banner instead of a label). Kept off the hot tune path (Phase 2 cadence).
_STATION_TEXT_WAIT = 5

# `-z` does not bound the read: one `-D` call on the Pi took 18.5 s, holding the
# board lock the whole time. Past this hard limit the process is killed and the
# read counts as "no text"; the next poll tries again.
STATION_TEXT_TIMEOUT_SECONDS = 6.0

# DAB text is EBU Latin (ETSI TS 101 756, table C.1), not CP1252: 0x91 is "ä",
# not "‘". Bytes 0x80-0xFF in table order; below 0x80 it matches ASCII.
_EBU_LATIN_HIGH = (
    "áàéèíìóòúùÑÇŞß¡Ĳ"
    "âäêëîïôöûüñçşğıĳ"
    "ªα©‰Ğěňőπ€£$←↑→↓"
    "º¹²³±İńűµ¿÷°¼½¾§"
    "ÁÀÉÈÍÌÓÒÚÙŘČŠŽ\u0110Ŀ"  # 0xCE is Đ (D with stroke), not Ð (Eth)
    "ÂÄÊËÎÏÔÖÛÜřčšžđŀ"
    "ÃÅÆŒŷÝÕØÞŊŔĆŚŹŦð"
    "ãåæœŵýõøþŋŕćśźŧÿ"
)
_EBU_LATIN = {0x80 + i: ch for i, ch in enumerate(_EBU_LATIN_HIGH)}

# The board prints each non-ASCII byte as " 0x" followed by the raw byte.
_BOARD_ESCAPE = re.compile(rb" ?0x([\x80-\xff])")

# Banner / preamble lines `radio_cli` prints ahead of (or instead of) the real
# station-text label; the soak test confirmed a `-D` call may return ONLY these.
# `_parse_station_text` drops any line containing one of these markers so a
# banner-only payload correctly resolves to "no text" (hide the line), NOT the
# naive "take the last line" (which is the banner when text isn't ready).
_STATION_TEXT_BANNERS = (
    "Running with DAB firmware",
    "SPI bus enabled",
    "radio_cli",
    "Starting",
    "GNU",
    "GPL",
    "warranty",
    "free software",
    "Copyright",
    "Please note",
    "restricted rights",
)


def _valid_ensembles(dabinfo: dict[str, Any]) -> list[dict[str, Any]]:
    """The ensembles the board could decode; the others carry no usable services."""
    return [e for e in dabinfo.get("ensembleList", []) if e["DigradStatus"]["valid"]]


def parse_stations(dabinfo: dict[str, Any]) -> list[Station]:
    """Parse a `radio_cli -b D -u` capture into positionally-ided stations.

    A faithful port of the original `read_stations` parse: walk every *valid*
    ensemble, keep its audio services (skip data services), and carry the
    board's tuning triple.
    """
    stations: list[Station] = []
    for ensemble in _valid_ensembles(dabinfo):
        digrad = ensemble["DigradStatus"]
        tune_idx = digrad["tune_index"]
        for service in ensemble["DigitalServiceList"]["ServiceList"]:
            if service["AudioOrDataFlag"]:
                continue  # data service, not audio
            stations.append(
                Station(
                    id=len(stations),
                    name=service["Label"],
                    srvid=service["ServId"],
                    compid=service["ComponentList"][0]["comp_ID"],
                    tune_idx=tune_idx,
                    fic=digrad["FIC_quality"],
                    rssi=digrad["rssi"],
                    valid=True,
                )
            )
    return stations


def _scan_result(dabinfo: dict[str, Any]) -> ScanResult:
    """The stations of a scan capture plus its ensemble counts for the log."""
    return ScanResult(
        stations=parse_stations(dabinfo),
        ensembles=len(dabinfo.get("ensembleList", [])),
        valid_fics=[e["DigradStatus"]["FIC_quality"] for e in _valid_ensembles(dabinfo)],
    )


def _signal_from_digrad(digrad: dict[str, Any]) -> Signal:
    """Normalize a raw DigradStatus into the wire signal (FIC 0 when invalid)."""
    valid = bool(digrad["valid"])
    return {
        "fic": digrad["FIC_quality"] if valid else 0,
        "rssi": digrad["rssi"],
        "valid": valid,
    }


def _extract_digrad(text: str) -> dict[str, Any]:
    """Parse a `radio_cli -d -j` capture into its `DigradStatus` object.

    The output is one JSON object prefixed by banner "message" lines, so slice
    from the first `{` before `json.loads` (duplicate keys resolve last-wins,
    which is what the board intends).
    """
    obj = json.loads(text[text.index("{") :])
    return cast(dict[str, Any], obj["DigradStatus"])


def _decode_ebu_latin(raw: bytes) -> str:
    """Map every byte through EBU Latin; total, so it can never fail to decode."""
    return raw.decode("latin-1").translate(_EBU_LATIN)


# What a missing, unreadable or malformed scan file raises on the way to core types
# (UnicodeDecodeError and json.JSONDecodeError are ValueErrors; KeyError a LookupError).
_CAPTURE_ERRORS = (OSError, ValueError, LookupError, TypeError)


def _read_scan_file(path: Path) -> ScanResult:
    """Read and parse a scan capture file; any read/parse failure becomes `BoardError`.

    radio_cli writes station labels as raw EBU Latin bytes (e.g. 0xD7 "Ö"), not
    UTF-8, so the file is decoded byte-wise before `json.loads`.
    """
    try:
        return _scan_result(json.loads(_decode_ebu_latin(path.read_bytes())))
    except _CAPTURE_ERRORS as exc:
        raise BoardError(f"unreadable scan result {path}: {exc!r}") from exc


def _parse_station_text(raw: bytes) -> str | None:
    """Decode a `radio_cli -D` capture defensively into a label, or None.

    The board emits EBU Latin bytes (0x97 crashes strict UTF-8 — a hard soak
    constraint), each prefixed with " 0x"; drop the prefix and map every byte, so
    nothing can fail to decode. Blank and banner/preamble lines are dropped; the
    last surviving line is the label, or None when nothing survives (→ the UI
    hides the now-playing line).
    """
    text = _decode_ebu_latin(_BOARD_ESCAPE.sub(rb"\1", raw))
    kept = [
        line.strip()
        for line in text.splitlines()
        if line.strip() and not any(marker in line for marker in _STATION_TEXT_BANNERS)
    ]
    return kept[-1] if kept else None


class RadioCli:
    """Async wrapper around the uGreen `radio_cli` board CLI; implements `ports.Board`."""

    def __init__(
        self,
        path: str,
        scan_dir: Path,
        stations_path: Path,
        text_timeout: float = STATION_TEXT_TIMEOUT_SECONDS,
    ) -> None:
        self._path = path
        self._text_timeout = text_timeout
        # `scan()` runs radio_cli here (so its ensemblescan__.json lands in a
        # known, writable place) and reads the result back.
        self._scan_dir = scan_dir
        # The cached scan read at startup (README: `cp ensemblescan__.json`).
        # Both paths come from `__main__`, the one place that names them.
        self._stations_path = stations_path

    async def boot(self) -> None:
        """Load DAB firmware + boot, analog (built-in DAC) output."""
        await self._run("-b", "D", "-o", "0")

    async def shutdown(self) -> None:
        """Stop the board (silences audio); used by systemd ExecStop too."""
        await self._run("-k")

    async def set_volume(self, raw_0_63: int) -> None:
        """Set volume in the board's native 0-63 range."""
        await self._run("-l", str(raw_0_63))

    async def tune(self, station: Station) -> None:
        """Tune to a service: component id, service id, ensemble tune index."""
        await self._run(
            "-c", str(station.compid), "-e", str(station.srvid), "-f", str(station.tune_idx), "-p"
        )

    async def scan(self) -> ScanResult:
        """Full ensemble scan (reboots the board, ~30s); returns the parsed stations.

        radio_cli writes the result to `ensemblescan__.json` in its working dir
        (NOT stdout), so we run it in `scan_dir` and read the file back. A
        trailing `-k` (in the plan's original flags) shuts the board down before
        the scan completes, so it is deliberately omitted.
        """
        await self._run("-b", "D", "-u", cwd=self._scan_dir)
        return _read_scan_file(self._scan_dir / _SCAN_FILENAME)

    async def read_signal(self) -> Signal:
        """Read the live signal of the currently-tuned ensemble (`-d -j`)."""
        return _signal_from_digrad(_extract_digrad(await self._run("-d", "-j")))

    def saved_stations(self) -> list[Station]:
        """Parse the cached scan; an absent file is a never-scanned Pi, not an error.

        A present but unreadable/malformed cache raises `BoardError`.
        """
        if not self._stations_path.exists():
            return []
        return _read_scan_file(self._stations_path).stations

    async def station_text(self) -> str | None:
        """Read the live now-playing text (`-D`), decoded defensively; None if empty.

        A read past the time limit is killed and also gives None.
        """
        try:
            raw = await self._run_bytes(
                "-D", "-z", str(_STATION_TEXT_WAIT), timeout=self._text_timeout
            )
        except TimeoutError:
            return None
        return _parse_station_text(raw)

    async def _run(self, *args: str, cwd: Path | None = None) -> str:
        """Run the board CLI and return decoded stdout (raises on non-zero exit)."""
        return (await self._run_bytes(*args, cwd=cwd)).decode()

    async def _run_bytes(
        self, *args: str, cwd: Path | None = None, timeout: float | None = None
    ) -> bytes:
        """Run the board CLI and return raw stdout bytes; `BoardError` on a non-zero exit.

        Past `timeout` (`TimeoutError`) or when cancelled, the process is killed
        and reaped before the error propagates, so it never outlives the call.
        """
        proc = await asyncio.create_subprocess_exec(
            self._path,
            *args,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            # the scan prints a location questionnaire to stdin; never block on it
            stdin=asyncio.subprocess.DEVNULL,
            cwd=None if cwd is None else str(cwd),
        )
        try:
            stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout)
        finally:
            if proc.returncode is None:
                proc.kill()
                await proc.wait()
        if proc.returncode != 0:
            raise BoardError(
                f"radio_cli {' '.join(args)} exited {proc.returncode}: "
                f"{stderr.decode(errors='replace').strip()}"
            )
        return stdout
