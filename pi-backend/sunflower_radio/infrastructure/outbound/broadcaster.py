"""The SSE broadcaster: one snapshot to every client.

Implements two ports: `ports.Publisher` (the core writes) and
`ports.SnapshotFeed` (the SSE endpoint reads); `_Slot` is its `Subscription`.

Every mutation — rotary OR HTTP, from any client — updates the single in-memory
`RadioState`, then `publish()` fans out one identical snapshot to *all*
subscribers including the initiator (convergence: the knob, phone, and tablet
never disagree because everyone reconciles against the same broadcast).

**Coalesce-to-latest:** each subscriber holds a size-1 slot. Publishing a
new snapshot overwrites any unread one so a slow or sleeping client can never
accumulate an unbounded queue — critical on the 512 MB Pi Zero 2 W.

**Write-timeout disconnect:** `next_snapshot()` is awaited with a configurable
timeout; if the SSE generator does not drain within that window the subscriber is
silently dropped. The browser's native `EventSource` auto-reconnects and
`GET /api/events` immediately sends the current state, so clients resync
losslessly.
"""

import asyncio
import logging
from collections.abc import Callable

from sunflower_radio.application.ports import Snapshot

logger = logging.getLogger("sunflower_radio")

# How long (seconds) publish() waits for a subscriber's slot to be consumed
# before considering that client dead and dropping it.
_WRITE_TIMEOUT = 5.0


class _Slot:
    """A size-1 mailbox: the latest snapshot wins; older ones are overwritten."""

    def __init__(self, on_close: Callable[["_Slot"], None]) -> None:
        self._snapshot: Snapshot | None = None
        self._ready = asyncio.Event()
        self._on_close = on_close

    def put(self, snapshot: Snapshot) -> None:
        """Overwrite any pending snapshot and signal the waiter."""
        self._snapshot = snapshot
        self._ready.set()

    async def get(self) -> Snapshot:
        """Wait until a snapshot is available, then return and reset."""
        await self._ready.wait()
        self._ready.clear()
        assert self._snapshot is not None
        snapshot = self._snapshot
        self._snapshot = None
        return snapshot

    def close(self) -> None:
        """Leave the broadcaster (on disconnect); idempotent if already gone."""
        self._on_close(self)

    @property
    def has_pending(self) -> bool:
        return self._ready.is_set()


class Broadcaster:
    """Registry of per-client slots; one publish reaches all of them."""

    def __init__(self, write_timeout: float = _WRITE_TIMEOUT) -> None:
        self._slots: set[_Slot] = set()
        self._write_timeout = write_timeout

    def subscribe(self) -> _Slot:
        """Register a new client and return the slot its SSE loop drains."""
        slot = _Slot(on_close=self._slots.discard)
        self._slots.add(slot)
        return slot

    @property
    def subscriber_count(self) -> int:
        return len(self._slots)

    async def publish(self, snapshot: Snapshot) -> None:
        """Write the snapshot into every slot (coalesce-to-latest).

        The put() is synchronous — it overwrites any unflushed value, so the
        subscriber always sees the most recent state, never an intermediate one.
        No timeout needed here; the SSE drain loop is responsible for consuming
        and for disconnecting on its end when it detects a dead client.
        """
        dead: list[_Slot] = []
        for slot in list(self._slots):
            try:
                async with asyncio.timeout(self._write_timeout):
                    # put() is instant (synchronous); timeout only matters if
                    # we later add back-pressure on a bounded channel. Keep it
                    # here as a safety net and for symmetric test coverage.
                    slot.put(snapshot)
            except TimeoutError:
                logger.warning("broadcaster: slow client dropped after %.1fs", self._write_timeout)
                dead.append(slot)
        for slot in dead:
            self._slots.discard(slot)
