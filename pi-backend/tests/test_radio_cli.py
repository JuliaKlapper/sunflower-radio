"""Unit tests for the pure RadioCli parse/decode helpers (no subprocess).

`_extract_digrad` and `_parse_station_text` are the normalization split that
keeps the subprocess seam a dumb translator: the flaky, board-specific quirks
(banner "message" lines ahead of the JSON; CP1252 now-playing bytes that crash
strict UTF-8; banner-only text payloads) are handled here and unit-tested cheaply.
"""

from sunflower_radio.radio_cli import _extract_digrad, _parse_station_text


def test_extract_digrad_parses_banner_prefixed_json() -> None:
    raw = (
        "Running with DAB firmware 3.2.1\n"
        "SPI bus enabled\n"
        '{"message": "digrad_status", "DigradStatus": '
        '{"valid": 1, "rssi": 50, "FIC_quality": 63, "tune_index": 2}}\n'
    )
    assert _extract_digrad(raw) == {
        "valid": 1,
        "rssi": 50,
        "FIC_quality": 63,
        "tune_index": 2,
    }


def test_parse_station_text_decodes_cp1252_and_filters_banners() -> None:
    # 0x97 is a CP1252 em dash; strict UTF-8 would raise on it (soak constraint).
    raw = b"Running with DAB firmware 3.2.1\nSPI bus enabled\nThe Weeknd \x97 Blinding Lights\n"
    assert _parse_station_text(raw) == "The Weeknd — Blinding Lights"


def test_parse_station_text_returns_none_for_a_banner_only_payload() -> None:
    # ~1-in-3 `-D` reads return only the preamble; that must resolve to "no text"
    # (hide the line), NOT the naive "take the last line" (which is the banner).
    raw = b"Running with DAB firmware 3.2.1\nSPI bus enabled\n"
    assert _parse_station_text(raw) is None


def test_parse_station_text_drops_the_vendor_licence_notice() -> None:
    # The real board also prints a one-line vendor licence notice; with no
    # now-playing text ready it was the last surviving line and showed as the label.
    raw = (
        b"Running with DAB firmware 3.2.1\n"
        b"Please note: this software is vendor property and comes with restricted rights.\n"
    )
    assert _parse_station_text(raw) is None
