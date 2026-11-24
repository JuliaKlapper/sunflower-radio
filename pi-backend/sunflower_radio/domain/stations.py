"""Station — one tunable audio service, the core's entity.

It carries the board's tuning triple (`srvid`, `compid`, `tune_idx`). The `id`
is purely positional — the station's index in the list. `id`, `name`, and the
scan-time `fic`/`rssi`/`valid` quality reach the wire as `quality`;
`srvid/compid/tune_idx` stay server-side. Parsing the board's scan JSON into
stations is the board adapter's job (`radio_cli.parse_stations`).
"""

from dataclasses import dataclass


@dataclass
class Station:
    """One tunable audio service. `id` is the ephemeral positional wire id."""

    id: int
    name: str
    srvid: int
    compid: int
    tune_idx: int
    # Scan-time signal quality, carried from the ensemble's DigradStatus.
    # Defaulted + trailing so existing `Station(...)` literals still construct.
    fic: int = 0
    rssi: int = 0
    valid: bool = True
