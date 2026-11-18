"""The ports: what the core needs from the outside world, in the core's own words.

Hexagonal rule: every import arrow points inward. The core (`domain/` and
`application/`) imports only itself and the standard library; the adapters in
`infrastructure/inbound/` and `infrastructure/outbound/` import the core and
satisfy these Protocols structurally, without inheriting from them.
`tests/test_architecture.py` enforces the rule.

Driving side (the world calls in): `EventSource` delivers knob events; the
public methods of `Dispatcher` are the port that `api.py` calls.
Driven side (the core calls out): `Board`, `SettingsStore`, `Publisher`.
`SnapshotFeed` is the read face of the same fan-out: `api.py` subscribes to it
for SSE, so the HTTP edge never touches the concrete broadcaster.
"""

from collections.abc import AsyncIterator
from dataclasses import dataclass
from typing import Any, Protocol

from sunflower_radio.domain.state import Settings
from sunflower_radio.domain.stations import Station

Snapshot = dict[str, Any]

# Live reception of the tuned station: {fic, rssi, valid}, FIC 0 when invalid.
Signal = dict[str, Any]


# ------------------------------------------------------------------ driving
@dataclass(frozen=True)
class RotaryEvent:
    """One detent of the encoder. `direction` is +1 (cw) or -1 (ccw)."""

    direction: int


@dataclass(frozen=True)
class ButtonEvent:
    """A push-button state transition. `pressed` True = down, False = release."""

    pressed: bool


Event = RotaryEvent | ButtonEvent


class EventSource(Protocol):
    """Async source of normalized input events (the dispatch loop consumes this)."""

    def events(self) -> AsyncIterator[Event]: ...


# ------------------------------------------------------------------- driven
class BoardError(Exception):
    """The radio board failed a command (→ 503 at the HTTP edge)."""


@dataclass(frozen=True)
class ScanResult:
    """A finished ensemble scan: the new station list plus what to log about it."""

    stations: list[Station]
    ensembles: int
    # FIC quality of each valid ensemble, for the scan summary log.
    valid_fics: list[int]


class Board(Protocol):
    """The DAB board. Every method may raise `BoardError`."""

    async def boot(self) -> None: ...

    async def shutdown(self) -> None: ...

    async def set_volume(self, raw_0_63: int) -> None: ...

    async def tune(self, station: Station) -> None: ...

    async def scan(self) -> ScanResult: ...

    async def read_signal(self) -> Signal: ...

    async def station_text(self) -> str | None: ...

    def saved_stations(self) -> list[Station]:
        """The station list from the last saved scan; empty when there is none."""
        ...


class SettingsStore(Protocol):
    """Where volume + station survive a restart. `save` raises `OSError` on failure."""

    def load(self) -> Settings: ...

    def save(self, settings: Settings) -> None: ...


class Publisher(Protocol):
    """Fans each snapshot out to every watching client."""

    @property
    def subscriber_count(self) -> int: ...

    async def publish(self, snapshot: Snapshot) -> None: ...


class Subscription(Protocol):
    """One client's view of the feed: waits for the latest unread snapshot."""

    async def get(self) -> Snapshot: ...

    def close(self) -> None:
        """Stop receiving snapshots (on disconnect); idempotent."""


class SnapshotFeed(Protocol):
    """Where a client subscribes to every published snapshot."""

    def subscribe(self) -> Subscription: ...
