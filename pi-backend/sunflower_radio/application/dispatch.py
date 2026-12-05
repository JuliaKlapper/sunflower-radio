"""The dispatch layer: the single mutation path for rotary events AND HTTP commands.

Mirrors the two-mode knob of the original simple-dab-radio.py by Bernhard Bablok
(commit 4ca7605, lines 182-203): the push button toggles between VOLUME and TUNER
mode (acting on the *release*, like the original `key_up`), a turn in VOLUME mode
sets the board volume, and a turn in TUNER mode advances the station and tunes it.

Every mutation — whether it arrived as a rotary `Event` or as an HTTP command
(Phase 6 `api.py`) — funnels through this one class so there is a single shape of
truth: mutate `RadioState`, drive the `Board`, then publish the resulting
snapshot to all SSE clients including the initiator (server-authoritative
convergence). The publisher is optional so the Phase-4/5 unit tests that assert
only on the board argv keep working without an SSE layer.

Hexagonal: this module imports only the core and `ports`. It never learns that
the board is a subprocess, the store a JSON file, or the publisher SSE; the
composition root (`__main__`) plugs those adapters in.
"""

import asyncio
import enum
import logging
import time
from collections.abc import Callable
from datetime import datetime

from sunflower_radio.application.ports import (
    Board,
    ButtonEvent,
    Event,
    EventSource,
    Publisher,
    RotaryEvent,
    ScanResult,
    SettingsStore,
    Snapshot,
)
from sunflower_radio.domain.state import RadioState, Selection, Settings
from sunflower_radio.domain.stations import Station

logger = logging.getLogger("sunflower_radio")

# Holding the push button at least this long triggers a full rescan; a shorter
# press keeps its legacy meaning (toggle VOLUME ↔ TUNER). The button emits one
# key-down and one key-up with no autorepeat, so "held" is just the interval.
LONG_PRESS_SECONDS = 2.0

# The live signal poll cadence (subscriber-gated) and the slower now-playing-text
# beat: text is read only every Nth tick (plus promptly on tune), decoupled so
# its flaky ~4 s `-D` read never delays the 4 s signal cadence.
POLL_INTERVAL_SECONDS = 4.0
TEXT_EVERY_TICKS = 3

# Debounced degrade-WARN: a live FIC below this threshold, sustained
# for longer than the debounce, logs exactly one WARN — a brief dip stays quiet.
DEGRADE_FIC_THRESHOLD = 30
DEGRADE_DEBOUNCE_SECONDS = 10.0


class StationNotFound(Exception):
    """An HTTP command referenced a station id outside the current list (→ 404)."""

    def __init__(self, station_id: int) -> None:
        super().__init__(f"No station with id {station_id}")
        self.station_id = station_id


class RadioBusy(Exception):
    """A scan is already in progress; a second concurrent request is rejected (→ 409)."""


# How long the knob must rest before a volume change is written to the SD card.
SAVE_DELAY_SECONDS = 1.0


class Mode(enum.Enum):
    VOLUME = enum.auto()
    TUNER = enum.auto()


class Dispatcher:
    """Routes input events and HTTP commands to state mutations + board calls."""

    def __init__(
        self,
        state: RadioState,
        board: Board,
        publisher: Publisher | None = None,
        clock: Callable[[], float] = time.monotonic,
        wall_clock: Callable[[], datetime] = lambda: datetime.now().astimezone(),
        settings_store: SettingsStore | None = None,
        save_delay: float = SAVE_DELAY_SECONDS,
    ) -> None:
        self._state = state
        # Where volume + station are saved on every change (None = don't save).
        self._settings_store = settings_store
        # What the file holds now; `start()` sets it to the settings it restores.
        self._saved: Settings | None = None
        # Volume saves wait until the knob settles, so a fast turn is one write.
        self._save_delay = save_delay
        self._pending_save: asyncio.TimerHandle | None = None
        self._board = board
        self._publisher = publisher
        self._mode = Mode.VOLUME
        self._scanning = False
        self._clock = clock
        self._wall_clock = wall_clock
        self._pressed_at: float | None = None
        # Serializes EVERY board call (tune/volume/scan/poll reads) so the ~4 s
        # signal poll can never interleave with a tune or a 30 s scan.
        self._board_lock = asyncio.Lock()
        # Set on every tune so the next poll tick refreshes now-playing text
        # promptly (off its slower beat), decoupled from the flaky `-D` read.
        self._text_dirty = False
        # The previous raw text read, so an empty spell is logged once, not per read.
        self._last_text_read: str | None = None
        # Debounced degrade-WARN state: when the live FIC first
        # dropped below the threshold, the FIC it dropped from, and whether this
        # episode has already been warned about.
        self._degraded_since: float | None = None
        self._degrade_from_fic = 0
        self._degrade_warned = False
        # The last live FIC observed by the poll, so a drop reports old→new.
        self._last_fic: int | None = None

    # -------------------------------------------------------------- lifecycle
    async def start(self) -> None:
        """Restore volume + station, reconcile BEFORE tuning, then boot and tune.

        A never-scanned Pi has no saved station list: it boots into the
        "no stations — rescan" state instead of crashing.
        """
        settings = Settings()
        if self._settings_store is not None:
            settings = self._settings_store.load()
            self._saved = settings
        self._state.stations = self._board.saved_stations()
        if self._state.stations:
            logger.info("loaded %d saved stations", len(self._state.stations))
        else:
            logger.warning("no saved station list — booting the no-stations state")
        self._state.volume = settings.volume
        self._state.reconcile(settings.selection)
        if self._state.advisory is not None:
            logger.warning("reconcile advisory: %s", self._state.advisory)
        logger.info(
            "booting board; restoring volume %d%% (raw %d)",
            self._state.volume,
            self._state.raw_volume,
        )
        async with self._board_lock:
            await self._board.boot()
            await self._board.set_volume(self._state.raw_volume)
            station = self._state.current_station
            if station is not None:
                logger.info("tuning to #%d %s", station.id, station.name)
                await self._board.tune(station)

    async def stop(self) -> None:
        """Save volume + station, then silence the board (graceful shutdown)."""
        logger.info("shutting down: saving settings and stopping board")
        self.save_settings()
        await self._board.shutdown()

    # ----------------------------------------------------------------- rotary
    async def run(self, source: EventSource) -> None:
        """Consume events from the source until it is exhausted."""
        async for event in source.events():
            await self.handle(event)

    async def handle(self, event: Event) -> None:
        if isinstance(event, ButtonEvent):
            if event.pressed:
                self._pressed_at = self._clock()
                return
            pressed_at, self._pressed_at = self._pressed_at, None
            # A stray release (no recorded press) has no duration → treat as short.
            held = None if pressed_at is None else self._clock() - pressed_at
            if held is not None and held >= LONG_PRESS_SECONDS:
                logger.info("long-press (%.1fs) → rescan", held)
                try:
                    await self.scan()
                except RadioBusy:
                    logger.info("long-press scan ignored: scan already running")
                except Exception:  # a board/scan failure must not kill the rotary loop
                    logger.exception("long-press scan failed")
            else:  # short press (or stray release) toggles mode, matching legacy key_up
                self._mode = Mode.TUNER if self._mode is Mode.VOLUME else Mode.VOLUME
                logger.info("mode → %s", self._mode.name)
            return

        if isinstance(event, RotaryEvent):
            if self._mode is Mode.VOLUME:
                self._state.step_volume(event.direction)
                logger.info("volume → %d%% (raw %d)", self._state.volume, self._state.raw_volume)
                async with self._board_lock:
                    await self._board.set_volume(self._state.raw_volume)
                self._save_settings_soon()
            else:
                self._state.step_station(event.direction)
                station = self._state.current_station
                if station is not None:
                    await self._tune_and_report(station)
            await self._broadcast()

    # ------------------------------------------------------------ HTTP commands
    async def set_volume(self, volume: int) -> Snapshot:
        """Set the absolute volume (0-100, clamped), drive the board, broadcast."""
        self._state.volume = max(0, min(100, volume))
        logger.info("volume → %d%% (raw %d)", self._state.volume, self._state.raw_volume)
        async with self._board_lock:
            await self._board.set_volume(self._state.raw_volume)
        self._save_settings_soon()
        return await self._broadcast()

    async def set_station(self, station_id: int) -> Snapshot:
        """Tune to a station by its positional wire id; 404 if it isn't in the list."""
        if not 0 <= station_id < len(self._state.stations):
            raise StationNotFound(station_id)
        self._state.station_index = station_id
        station = self._state.current_station
        assert station is not None  # in-range index on a non-empty list
        await self._tune_and_report(station)
        return await self._broadcast()

    async def scan(self) -> Snapshot:
        """Full ensemble rescan: reload the list, reconcile the selection, retune.

        Raises `RadioBusy` (→ 409) if a scan is already in progress so that
        concurrent requests never interleave on the single-threaded board.
        """
        if self._scanning:
            raise RadioBusy("scan already in progress")
        self._scanning = True
        try:
            logger.info("scan starting — full ensemble rescan (~30s, audio drops)")
            selection = Selection.of(self._state.current_station)
            try:
                async with self._board_lock:
                    result = await self._board.scan()
            except Exception:
                await self._retune_after_failed_scan()
                raise
            # Only a scan that succeeded makes the old text and history stale.
            self._state.station_text = None
            self._state.clear_recent_texts()
            self._state.stations = result.stations
            self._log_scan_summary(result)
            self._state.reconcile(selection)
            if self._state.advisory is not None:
                logger.warning("rescan advisory: %s", self._state.advisory)
            station = self._state.current_station
            if station is not None:
                await self._tune_and_report(station)
            return await self._broadcast()
        finally:
            self._scanning = False

    async def _retune_after_failed_scan(self) -> None:
        """The scan rebooted the board (silent, FIC 0): tune the playing station again.

        The station list and now-playing text are unchanged, so only the board is
        retuned. A failing retune is logged, never raised: the caller re-raises
        the scan error, which is the one worth reporting.
        """
        station = self._state.current_station
        if station is None:
            return
        logger.warning("scan failed — retuning #%d %s", station.id, station.name)
        try:
            async with self._board_lock:
                await self._board.tune(station)
                self._state.signal = await self._board.read_signal()
        except Exception:
            logger.exception("retune after failed scan failed")
            return
        self._text_dirty = True

    # ----------------------------------------------------------- signal / poll
    async def _tune_and_report(self, station: Station) -> None:
        """Tune, read the resulting signal, and log it — the shared tune path.

        Runs regardless of subscribers (headless-safe): the tune and
        its confirming `read_signal()` read are atomic under the board lock so a
        poll can never wedge between them. Sets `state.signal` immediately and
        clears the now-playing text (stale for the new station); the `_text_dirty`
        flag makes the next poll tick refresh the text off its slower beat —
        the flaky `-D` read is kept off the hot tune path.
        """
        async with self._board_lock:
            await self._board.tune(station)
            signal = await self._board.read_signal()
        self._state.signal = signal
        self._state.station_text = None
        self._state.clear_recent_texts()
        self._text_dirty = True
        self.save_settings()
        # A fresh tune is a new degrade episode; seed the baseline FIC for old→new.
        self._last_fic = signal["fic"]
        self._degraded_since = None
        self._degrade_warned = False
        logger.info(
            "tune → #%d %s · FIC %d rssi %d valid=%d",
            station.id,
            station.name,
            signal["fic"],
            signal["rssi"],
            int(signal["valid"]),
        )

    def _save_settings_soon(self) -> None:
        """Save once no further volume change arrives within the save delay."""
        if self._pending_save is not None:
            self._pending_save.cancel()
        self._pending_save = asyncio.get_running_loop().call_later(
            self._save_delay, self.save_settings
        )

    def save_settings(self) -> None:
        """Save volume + station now when they changed, so a restart or power cut keeps them.

        Also writes a volume change still waiting in `_save_settings_soon`. With
        no station (missing cache, empty rescan) the remembered one is kept. A
        failed write is logged, never raised: it must not break a tune or shutdown.
        """
        if self._pending_save is not None:
            self._pending_save.cancel()
            self._pending_save = None
        if self._settings_store is None:
            return
        selection = Selection.of(self._state.current_station)
        if selection is None and self._saved is not None:
            selection = self._saved.selection
        settings = Settings(volume=self._state.volume, selection=selection)
        if settings == self._saved:
            return
        try:
            self._settings_store.save(settings)
        except OSError as exc:
            logger.warning("could not save settings: %s", exc)
            return
        self._saved = settings

    def _log_text_read(self, text: str | None, before: str | None) -> None:
        """Log what the station sent, on change only, to debug a stale now-playing card."""
        after = self._state.station_text
        if text is not None:
            if text != before:
                logger.info("text → %s", text)
        elif before is not None and after is None:
            logger.info("text cleared — empty past the grace period")
        elif after is not None and self._last_text_read is not None:
            logger.info("text read empty — keeping last text (grace)")
        self._last_text_read = text

    async def poll_once(self, text_due: bool) -> None:
        """One live-signal poll tick: subscriber-gated, lock-serialized.

        Skips entirely when no client is watching (gate-per-tick) or a
        scan is rebooting the board. Otherwise reads the live signal (and, on the
        text beat or right after a tune, the now-playing text) under the board
        lock, runs the debounced degrade check, and broadcasts. Routine polls are
        deliberately NOT logged (noise + SD-card wear); only a
        now-playing text *change* is.
        """
        if self._publisher is None or self._publisher.subscriber_count == 0:
            return
        if self._scanning:
            return
        station = self._state.current_station
        async with self._board_lock:
            signal = await self._board.read_signal()
            self._state.signal = signal
            if text_due or self._text_dirty:
                text = await self._board.station_text()
                before = self._state.station_text
                self._state.set_station_text(text, self._wall_clock())
                self._log_text_read(text, before)
                self._text_dirty = False
        if station is not None:
            self._check_degrade(station.name, signal["fic"])
        await self._broadcast()

    async def poll_signal_loop(
        self,
        interval: float = POLL_INTERVAL_SECONDS,
        text_every: int = TEXT_EVERY_TICKS,
    ) -> None:
        """Drive `poll_once` forever at `interval`; thin + time-driven (not unit-tested)."""
        tick = 0
        while True:
            await self.poll_once(tick % text_every == 0)
            tick += 1
            await asyncio.sleep(interval)

    def _check_degrade(self, name: str, fic: int) -> None:
        """Log one WARN when the live FIC stays below threshold past the debounce."""
        now = self._clock()
        if fic < DEGRADE_FIC_THRESHOLD:
            if self._degraded_since is None:
                self._degraded_since = now
                self._degrade_from_fic = fic if self._last_fic is None else self._last_fic
            elif not self._degrade_warned and now - self._degraded_since > DEGRADE_DEBOUNCE_SECONDS:
                logger.warning("signal degraded: %s FIC %d→%d", name, self._degrade_from_fic, fic)
                self._degrade_warned = True
        else:  # recovered → reset so a later drop can warn again
            self._degraded_since = None
            self._degrade_warned = False
        self._last_fic = fic

    # ----------------------------------------------------------------- internal
    def _log_scan_summary(self, result: ScanResult) -> None:
        """Log a one-line ensemble count plus per-valid-ensemble FIC."""
        logger.info(
            "scan: %d ensembles, %d valid, %d audio services",
            result.ensembles,
            len(result.valid_fics),
            len(result.stations),
        )
        logger.info(
            "scan valid ensembles: %s",
            ", ".join(f"FIC {fic}" for fic in result.valid_fics),
        )

    async def _broadcast(self) -> Snapshot:
        """Snapshot the state and fan it out to all SSE clients; return the snapshot."""
        snapshot = self._state.snapshot()
        if self._publisher is not None:
            await self._publisher.publish(snapshot)
        return snapshot
