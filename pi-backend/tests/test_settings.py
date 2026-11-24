"""Unit tests for settings load/save (~/.sunflower-radio.json).

Persists volume + the selection as ServId+Label (NOT a bare index), with
NO I2S keys. An absent file yields defaults (volume 70, no selection).
"""

import json
import os
from pathlib import Path

import pytest

from sunflower_radio.domain.state import Selection, Settings
from sunflower_radio.infrastructure.outbound.settings import (
    JsonSettingsStore,
    load_settings,
    save_settings,
)


def test_absent_file_yields_defaults(tmp_path: Path) -> None:
    settings = load_settings(tmp_path / "nope.json")
    assert settings == Settings(volume=70, selection=None)


def test_round_trip_persists_volume_and_servid_label(tmp_path: Path) -> None:
    path = tmp_path / "settings.json"
    original = Settings(volume=42, selection=Selection(srvid=300, label="Deutschlandfunk"))
    save_settings(original, path)
    assert load_settings(path) == original


def test_saved_file_carries_servid_label_and_no_i2s_keys(tmp_path: Path) -> None:
    path = tmp_path / "settings.json"
    save_settings(Settings(volume=10, selection=Selection(srvid=7, label="X")), path)
    raw = json.loads(path.read_text())
    assert raw["volume"] == 10
    assert raw["station"] == {"srvid": 7, "label": "X"}
    assert "i2s" not in raw


def test_save_with_no_selection_persists_null_station(tmp_path: Path) -> None:
    path = tmp_path / "settings.json"
    save_settings(Settings(volume=30, selection=None), path)
    raw = json.loads(path.read_text())
    assert raw["station"] is None
    assert load_settings(path) == Settings(volume=30, selection=None)


def test_unreadable_file_yields_defaults(tmp_path: Path) -> None:
    # A power cut can leave a half-written file; the radio must still boot.
    path = tmp_path / "settings.json"
    path.write_text('{"volume": 4')
    assert load_settings(path) == Settings()


def test_save_leaves_no_temp_file(tmp_path: Path) -> None:
    path = tmp_path / "settings.json"
    save_settings(Settings(volume=30), path)
    assert [p.name for p in tmp_path.iterdir()] == ["settings.json"]


@pytest.mark.parametrize("volume", [None, "70", 1.5, True, -1, 101])
def test_invalid_volume_falls_back_to_default(tmp_path: Path, volume: object) -> None:
    path = tmp_path / "settings.json"
    path.write_text(json.dumps({"volume": volume, "station": {"srvid": 7, "label": "X"}}))
    assert load_settings(path) == Settings(volume=70, selection=Selection(srvid=7, label="X"))


def test_save_flushes_to_disk_before_replacing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Without an fsync a power cut after the rename can leave an empty file.
    path = tmp_path / "settings.json"
    calls: list[str] = []
    real_fsync, real_replace = os.fsync, os.replace

    def fsync(fd: int) -> None:
        calls.append("fsync")
        real_fsync(fd)

    def replace(src: Path, dst: Path) -> None:
        calls.append("replace")
        real_replace(src, dst)

    monkeypatch.setattr(os, "fsync", fsync)
    monkeypatch.setattr(os, "replace", replace)
    save_settings(Settings(volume=30), path)
    assert calls[:2] == ["fsync", "replace"]
    assert load_settings(path).volume == 30


def test_json_store_round_trips_through_its_file(tmp_path: Path) -> None:
    # The SettingsStore adapter the dispatcher sees in production.
    store = JsonSettingsStore(tmp_path / "settings.json")
    assert store.load() == Settings()
    store.save(Settings(volume=30, selection=Selection(srvid=7, label="X")))
    assert JsonSettingsStore(tmp_path / "settings.json").load() == Settings(
        volume=30, selection=Selection(srvid=7, label="X")
    )


def test_json_store_raises_oserror_when_the_write_fails(tmp_path: Path) -> None:
    # The port promises OSError, which the dispatcher logs instead of crashing.
    store = JsonSettingsStore(tmp_path / "missing-dir" / "settings.json")
    with pytest.raises(OSError):
        store.save(Settings(volume=30))
