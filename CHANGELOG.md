# Changelog

## Unreleased

### Fixed

- **The knob no longer lags.** Clicks that pile up while the board is busy are applied
  together: one volume change, and in station mode one tune once the knob rests (the
  display follows every click). Knob and web commands no longer wait for the slow
  now-playing text read: it is cut short and retried on the next poll, and it can
  never take longer than 6 seconds.

## 1.0.0 – 2026-12-06

The first public release. Sunflower Radio replaces the original single-script
controller of [simple-dab-radio](https://github.com/bablokb/simple-dab-radio) with an
async service and a web UI.

### Added

- **One service owns the radio.** A single asyncio process drives uGreen's `radio_cli`
  board, the rotary encoder and an HTTP API with Server-Sent Events. The knob and every
  open browser show the same state within a moment; a change on one appears on all.
- **A web UI on the phone or computer.** A round dial with one petal per station,
  back and next buttons, an upright volume slider and a station list with signal bars.
  Dark by default, light with a switch in the header.
- **Installs as an app.** Add it to the iPhone home screen or install it from Chrome:
  it opens in its own window as "Sunflower", with a petal icon drawn from the dial.
- **What is playing.** The card under the dial shows the station's text. For a song it
  looks up the cover, album, year and a short artist bio; for a show it offers a
  "listen again" link. "Earlier on" lists the last texts of the station. Umlauts and
  other characters of the DAB character set show correctly.
- **Signal at a glance.** The live reception (FIC) beside the dial, and the reception
  of every station from the last scan in the list.
- **Rescan from the knob or the UI.** A long press on the knob or the Rescan button
  scans all DAB+ frequencies; afterwards the radio returns to the station you were
  listening to. A second scan while one runs is refused.
- **Remembers station and volume** across restarts and power cuts.
- **WiFi fallback.** If the home network is gone, the Pi joins a hotspot and stays
  reachable at the same `.local` address (`tools/network-setup`).
- **The version in the footer.** When a browser shows an old cached copy of the UI
  after an update, a notice offers to reload it.
- **Install and deploy scripts** (`tools/install`, `tools/deploy`), a systemd service,
  and a quality gate (`tools/check`: ruff, mypy, pytest, eslint, tsc, vitest,
  Playwright) that runs before every commit and in CI.
