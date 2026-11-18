"""RadioState — the pure, server-authoritative state core (above both seams).

Holds the canonical wire volume (0-100) and the current station selection,
and owns the two conversions the rest of the system depends on:

- volume 0-100 → hardware raw 0-63: the conversion lives here, NOT in
  the RadioCli wrapper, so the seam stays a dumb translator.
- the selection-reconciliation key (ServId → Label → fall back to index 0 +
  advisory): the single helper reused by `__main__` startup, the scan endpoint
  (Phase 6), and the Rescan UI (Phase 8). It never crashes on a missing/empty
  list and never silently tunes a vanished service.
"""

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any

from sunflower_radio.domain.stations import Station

_HARDWARE_MAX = 63  # the built-in DAC's raw volume ceiling (radio_cli -l 0..63)

# Advisory messages surfaced as an additive optional field on the snapshot
# (additive-only — no wire-contract break).
_NO_STATIONS = "No stations found — run a scan."
_STATION_UNAVAILABLE = "Previous station is unavailable — a rescan is recommended."

# "Earlier on": the snapshot sends up to 5 earlier texts; the private
# history also holds the current one, hence one more.
_RECENT_SHOWN = 5
_RECENT_KEPT = _RECENT_SHOWN + 1

# An empty text read keeps the last text this long: the board's -D read often
# returns only its banner, and stations pause between texts.
_TEXT_GRACE = timedelta(minutes=3)

# A fresh Pi (no settings saved yet) starts at this volume.
DEFAULT_VOLUME = 70


@dataclass(frozen=True)
class Selection:
    """A persisted station selection, by the two broadcaster-mutable keys."""

    srvid: int
    label: str

    @classmethod
    def of(cls, station: Station | None) -> "Selection | None":
        """The selection that identifies a station, or None for no station."""
        return None if station is None else cls(srvid=station.srvid, label=station.name)


@dataclass
class Settings:
    """What survives a restart: volume and the selected station (no I2S keys)."""

    volume: int = DEFAULT_VOLUME
    selection: Selection | None = None


@dataclass(frozen=True)
class RecentText:
    """A now-playing text and when it was first seen."""

    text: str
    at: datetime


@dataclass
class RadioState:
    """Mutable radio state: volume (0-100), the station list, and current index."""

    stations: list[Station]
    volume: int = 25
    station_index: int = 0
    advisory: str | None = field(default=None)
    # Live reception of the currently-tuned station, pushed on the SSE
    # snapshot: {fic,rssi,valid} or None before the first read. `station_text` is
    # the live now-playing label, or None when empty/stale.
    signal: dict[str, Any] | None = field(default=None)
    station_text: str | None = field(default=None)
    # Newest first, INCLUDES the current text; the snapshot omits it.
    _recent: list[RecentText] = field(default_factory=list, init=False, repr=False)
    _text_seen_at: datetime | None = field(default=None, init=False, repr=False)

    @property
    def raw_volume(self) -> int:
        """The current wire volume converted to the board's raw 0-63 range."""
        return round(self.volume * _HARDWARE_MAX / 100)

    def set_station_text(self, text: str | None, at: datetime) -> None:
        """Set the live text and record it in the recent history.

        None (an empty read) keeps the last text until it is `_TEXT_GRACE` old,
        then clears it; the history is left alone. A text already in the history
        (e.g. a rotating station slogan) moves to the front with the new `at`, so
        the list stays in time order.
        """
        if text is None:
            seen = self._text_seen_at
            if seen is None or at - seen >= _TEXT_GRACE:
                self.station_text = None
            return
        self.station_text = text
        self._text_seen_at = at
        self._recent = [e for e in self._recent if e.text != text]
        self._recent.insert(0, RecentText(text, at))
        del self._recent[_RECENT_KEPT:]

    def clear_recent_texts(self) -> None:
        """Forget the history (a new station or a rescan makes it meaningless)."""
        self._recent.clear()

    def step_volume(self, direction: int) -> None:
        """Nudge the volume by one detent, clamped to 0-100."""
        self.volume = max(0, min(100, self.volume + direction))

    def step_station(self, direction: int) -> None:
        """Advance the selection by one detent, wrapping; a no-op when empty."""
        if not self.stations:
            return
        self.station_index = (self.station_index + direction) % len(self.stations)

    @property
    def current_station(self) -> Station | None:
        """The currently-selected station, or None when the list is empty."""
        if not self.stations:
            return None
        return self.stations[self.station_index]

    def reconcile(self, persisted: Selection | None) -> None:
        """Resolve a persisted selection against the current list.

        Order: (1) match ServId; (2) else match Label; (3) else fall back to
        index 0 and raise the "previous station unavailable" advisory. An empty
        list yields the "no stations" advisory. A fresh boot with no persisted
        selection is NOT an error — index 0, no advisory.
        """
        if not self.stations:
            self.station_index = 0
            self.advisory = _NO_STATIONS
            return

        if persisted is not None:
            for index, station in enumerate(self.stations):
                if station.srvid == persisted.srvid:
                    self.station_index = index
                    self.advisory = None
                    return
            for index, station in enumerate(self.stations):
                if station.name == persisted.label:
                    self.station_index = index
                    self.advisory = None
                    return

        self.station_index = 0
        self.advisory = _STATION_UNAVAILABLE if persisted is not None else None

    def snapshot(self) -> dict[str, Any]:
        """The server-authoritative state for the wire/SSE.

        `advisory` is an additive optional field (null when clear).
        """
        station = self.current_station
        return {
            "volume": self.volume,
            "station": None if station is None else {"id": station.id, "name": station.name},
            "advisory": self.advisory,
            "signal": self.signal,
            "stationText": self.station_text,
            "recentTexts": [
                {"text": e.text, "at": e.at.isoformat(timespec="seconds")}
                for e in self._recent
                if e.text != self.station_text
            ][:_RECENT_SHOWN],
        }
