"""The SettingsStore adapter: ~/.sunflower-radio.json (volume + selection).

The selection is persisted as ServId + Label (the two broadcaster-mutable keys),
NOT the bare positional index the legacy code used — the index is recomputed
at startup by reconciling against the freshly-loaded station list. There are NO
I2S keys (dropped). An absent file yields defaults (volume 70, no selection),
so a fresh Pi boots cleanly. The dispatcher saves on every station change and
once the knob settles after a volume change, so a power cut keeps the last
choice; the write is atomic and flushed to the card.
"""

import json
import os
from pathlib import Path

from sunflower_radio.domain.state import DEFAULT_VOLUME, Selection, Settings

DEFAULT_SETTINGS_PATH = Path.home() / ".sunflower-radio.json"


class JsonSettingsStore:
    """Implements `ports.SettingsStore` with one JSON file, written atomically."""

    def __init__(self, path: Path = DEFAULT_SETTINGS_PATH) -> None:
        self._path = path

    def load(self) -> Settings:
        return load_settings(self._path)

    def save(self, settings: Settings) -> None:
        save_settings(settings, self._path)


def load_settings(path: Path = DEFAULT_SETTINGS_PATH) -> Settings:
    """Load settings, tolerating an absent or unreadable file (returns defaults)."""
    try:
        data = json.loads(path.read_text())
        station = data.get("station")
        selection = (
            Selection(srvid=station["srvid"], label=station["label"])
            if station is not None
            else None
        )
        volume = data.get("volume")
        # A hand-edited or damaged value must not crash startup (bool is an int).
        if type(volume) is not int or not 0 <= volume <= 100:
            volume = DEFAULT_VOLUME
        return Settings(volume=volume, selection=selection)
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return Settings()


def save_settings(settings: Settings, path: Path = DEFAULT_SETTINGS_PATH) -> None:
    """Write settings as JSON (volume + ServId/Label selection, no I2S keys)."""
    station = (
        None
        if settings.selection is None
        else {"srvid": settings.selection.srvid, "label": settings.selection.label}
    )
    # Write a temp file, flush it to the card, then rename over the old one: a
    # power cut leaves either the old or the new file, never a half-written one.
    tmp = path.with_name(path.name + ".tmp")
    with tmp.open("w") as f:
        f.write(json.dumps({"volume": settings.volume, "station": station}, indent=2))
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)
    # Flush the directory too, so the rename itself survives the power cut.
    dir_fd = os.open(path.parent, os.O_RDONLY)
    try:
        os.fsync(dir_fd)
    finally:
        os.close(dir_fd)
