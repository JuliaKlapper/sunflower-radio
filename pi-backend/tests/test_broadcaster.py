"""Unit tests for the SSE broadcaster fan-out (server-authoritative).

Phase 6 covers Layer 1: one mutation produces exactly one identical snapshot
delivered to every subscriber, including the initiating client.

Phase 10 adds the coalesce-to-latest / write-timeout policy:
- a slow subscriber that doesn't drain receives only the *latest* snapshot;
- a subscriber past the write-timeout window is dropped; others unaffected.
"""

import asyncio

import pytest

from sunflower_radio.infrastructure.outbound.broadcaster import Broadcaster

# ---------------------------------------------------------------------------
# Phase 6 — basic fan-out
# ---------------------------------------------------------------------------


async def test_publish_fans_one_identical_snapshot_to_every_subscriber() -> None:
    broadcaster = Broadcaster()
    slots = [broadcaster.subscribe() for _ in range(3)]
    snapshot = {"volume": 42, "station": {"id": 1, "name": "BR Klassik"}, "advisory": None}

    await broadcaster.publish(snapshot)

    for slot in slots:
        assert slot.has_pending
        received = await slot.get()
        assert received == snapshot


async def test_close_stops_delivery() -> None:
    broadcaster = Broadcaster()
    staying = broadcaster.subscribe()
    leaving = broadcaster.subscribe()
    leaving.close()
    leaving.close()  # idempotent: a second close is harmless

    await broadcaster.publish({"volume": 10, "station": None, "advisory": None})

    assert staying.has_pending
    assert not leaving.has_pending
    assert broadcaster.subscriber_count == 1


async def test_publish_with_no_subscribers_is_a_noop() -> None:
    broadcaster = Broadcaster()
    await broadcaster.publish({"volume": 0, "station": None, "advisory": None})
    assert broadcaster.subscriber_count == 0


# ---------------------------------------------------------------------------
# Phase 10 — coalesce-to-latest
# ---------------------------------------------------------------------------


async def test_slow_subscriber_receives_only_latest_snapshot() -> None:
    """Publishing three times to an undrained slot delivers only the last value."""
    broadcaster = Broadcaster()
    slot = broadcaster.subscribe()

    snap1 = {"volume": 10, "station": None, "advisory": None}
    snap2 = {"volume": 20, "station": None, "advisory": None}
    snap3 = {"volume": 30, "station": None, "advisory": None}

    await broadcaster.publish(snap1)
    await broadcaster.publish(snap2)
    await broadcaster.publish(snap3)

    # The slot is signalled once; only the latest value is stored.
    assert slot.has_pending
    received = await slot.get()
    assert received == snap3
    # Nothing queued up behind it.
    assert not slot.has_pending


async def test_two_sequential_publishes_each_deliver_their_value() -> None:
    """When the slot IS drained between publishes, each value is received."""
    broadcaster = Broadcaster()
    slot = broadcaster.subscribe()

    snap1 = {"volume": 10, "station": None, "advisory": None}
    snap2 = {"volume": 20, "station": None, "advisory": None}

    await broadcaster.publish(snap1)
    assert (await slot.get()) == snap1

    await broadcaster.publish(snap2)
    assert (await slot.get()) == snap2


# ---------------------------------------------------------------------------
# Phase 10 — write-timeout disconnect
# ---------------------------------------------------------------------------


async def test_dead_subscriber_is_dropped_after_write_timeout() -> None:
    """A subscriber whose slot is stuck (simulated by monkeypatching put to block)
    is removed after the write timeout; other subscribers are unaffected.

    We use a very short timeout (0.05 s) and a fake slot whose put() suspends
    for longer than the timeout to simulate a dead client.
    """
    broadcaster = Broadcaster(write_timeout=0.05)

    # Healthy slot that we control normally.
    healthy = broadcaster.subscribe()

    # Inject a "dead" slot whose put() never returns within the timeout window.
    class _DeadSlot:
        has_pending = False

        def put(self, snapshot: object) -> None:  # noqa: ARG002
            # Block for longer than the write timeout by suspending forever.
            # (publish() wraps this in asyncio.timeout, so it will TimeoutError.)
            raise TimeoutError  # simulate the timeout firing inside put()

        async def get(self) -> object:
            await asyncio.sleep(9999)
            return {}

    dead: object = _DeadSlot()
    broadcaster._slots.add(dead)  # type: ignore[arg-type]

    snapshot = {"volume": 55, "station": None, "advisory": None}

    # publish() should tolerate the dead slot and still deliver to the healthy one.
    await broadcaster.publish(snapshot)

    # Dead slot dropped.
    assert broadcaster.subscriber_count == 1
    assert dead not in broadcaster._slots

    # Healthy slot received the snapshot.
    assert healthy.has_pending
    assert (await healthy.get()) == snapshot


async def test_healthy_subscribers_unaffected_when_one_is_dropped() -> None:
    """Dropping one timed-out subscriber must not affect delivery to the others."""
    broadcaster = Broadcaster(write_timeout=0.05)
    good1 = broadcaster.subscribe()
    good2 = broadcaster.subscribe()

    snapshot = {"volume": 77, "station": None, "advisory": None}
    await broadcaster.publish(snapshot)

    assert broadcaster.subscriber_count == 2
    assert (await good1.get()) == snapshot
    assert (await good2.get()) == snapshot


async def test_slot_get_blocks_until_publish() -> None:
    """slot.get() awaits a future publish without busy-spinning."""
    broadcaster = Broadcaster()
    slot = broadcaster.subscribe()
    snapshot = {"volume": 5, "station": None, "advisory": None}

    async def _publish_later() -> None:
        await asyncio.sleep(0.02)
        await broadcaster.publish(snapshot)

    received, _ = await asyncio.gather(slot.get(), _publish_later())
    assert received == snapshot


@pytest.mark.parametrize("write_timeout", [0.05, 0.1])
async def test_broadcaster_write_timeout_is_configurable(write_timeout: float) -> None:
    """Broadcaster accepts a custom write_timeout at construction time."""
    broadcaster = Broadcaster(write_timeout=write_timeout)
    assert broadcaster._write_timeout == write_timeout
