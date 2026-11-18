"""Unit tests for the pure RadioCli parse/decode helpers (no subprocess).

`_extract_digrad` and `_parse_station_text` are the normalization split that
keeps the subprocess seam a dumb translator: the flaky, board-specific quirks
(banner "message" lines ahead of the JSON; EBU Latin now-playing bytes with the
board's " 0x" escape, which crash strict UTF-8; banner-only text payloads) are
handled here and unit-tested cheaply.
"""

from sunflower_radio.infrastructure.outbound.radio_cli import (
    _extract_digrad,
    _parse_station_text,
    _signal_from_digrad,
)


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


def test_signal_forces_fic_to_zero_when_invalid() -> None:
    signal = _signal_from_digrad({"valid": 0, "FIC_quality": 42, "rssi": 51})
    assert signal == {"fic": 0, "rssi": 51, "valid": False}


def test_parse_station_text_decodes_ebu_latin_and_filters_banners() -> None:
    # DAB text uses the EBU Latin charset (0x91 = ä, 0x99 = ü), and the board
    # writes each such byte as " 0x" plus the raw byte. Captured live from DLF.
    raw = (
        b"Running with DAB firmware 3.2.1\nSPI bus enabled\n"
        b"Fachkr 0x\x91fte: Interview Martin Sch 0x\x99tz\n"
    )
    assert _parse_station_text(raw) == "Fachkräfte: Interview Martin Schütz"


def test_parse_station_text_decodes_a_bare_ebu_byte() -> None:
    # Without the escape the byte is still EBU Latin (0x97 = ö); strict UTF-8
    # would raise on it (soak constraint).
    assert _parse_station_text(b"Gr\x97nemeyer\n") == "Grönemeyer"


def test_parse_station_text_decodes_d_with_stroke() -> None:
    # Table C.1: 0xCE is capital D with stroke (U+0110), partner of 0xDE (U+0111).
    assert _parse_station_text(b"\xceor\xdee\n") == "\u0110or\u0111e"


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
