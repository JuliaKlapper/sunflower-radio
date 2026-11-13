Sunflower Radio
===============

A DAB+ radio controller for the Raspberry Pi, using the DAB+-receiver board
from uGreen. A single async Python service owns the proprietary `radio_cli`
board, the rotary encoder, and a FastAPI HTTP+SSE API; a statically-exported
Next.js UI (served by the same process) and the physical knob are both
first-class control surfaces that converge in real time via server-authoritative
Server-Sent Events.

> **Attribution / licence.** `sunflower-radio` is a derivative work of
> [`simple-dab-radio`](https://github.com/bablokb/simple-dab-radio.git) by
> Bernhard Bablok and remains licensed under the **GPL-3.0** (see `LICENSE`).


Quick Start
-----------

1. Attach the DAB board and wire the rotary encoder (see [Hardware Setup](#hardware-setup)).
2. Install uGreen's `radio_cli` to `/usr/local/sbin/radio_cli` and check it plays.
3. On the Pi: clone this repo, download the pre-built web UI, run `sudo tools/install`
   (see [Software Setup](#software-setup)).
4. Reboot once, so the rotary knob is activated.
5. Open `http://<your-pi-hostname>.local` in a browser on the same network.


Hardware Requirements
---------------------

- A Raspberry Pi (Pi Zero 2 W recommended)
- The DAB+ board from uGreen (with long pins or a pin-multiplexer board)
- A rotary encoder
- Jumper wires
- A speaker connected to the Pi's 3.5 mm analogue output


Hardware Setup
--------------

Attach the DAB board to the Pi. Connect the rotary encoder as follows:

| Encoder pin | GPIO |
|-------------|------|
| CLK         | 17   |
| DATA        | 27   |
| SW (button) | 22   |
| Vcc         | 3V3  |
| GND         | GND  |


Software Setup
--------------

**1. Install `radio_cli`**

Copy the `radio_cli` binary from uGreen to `/usr/local/sbin/radio_cli` and
follow uGreen's guide to configure the board. Verify it works:

    radio_cli -b D -o 0    # boot the board, use analogue output

**2. Run an initial scan (optional)**

    radio_cli -b D -u
    cp ensemblescan__.json /root/stations.json

This writes the station list to `/root/stations.json`. The service loads this
file on startup and reloads it on demand via the Rescan button in the UI. You
can skip this step: without a station list the UI shows "No stations found" and
the Rescan button runs the first scan.

**3. Clone and get the web UI**

    git clone https://github.com/JuliaKlapper/sunflower-radio.git
    cd sunflower-radio
    curl -fL https://github.com/JuliaKlapper/sunflower-radio/releases/latest/download/web-out.tar.gz \
      | tar -xz -C web    # creates web/out/

The built UI (`web/out/`) is not part of the git repo; it is attached to each
[release](https://github.com/JuliaKlapper/sunflower-radio/releases). Alternatively,
build it yourself on a computer with Node.js 20+ and copy `web/out/` to the Pi
(building on a Pi Zero is slow and may run out of memory):

    npm --prefix web ci
    npm --prefix web run build

**4. Install**

    sudo tools/install

`tools/install` will:

- Create a venv at `/opt/sunflower-radio/venv` and install Python deps
- Deploy `pi-backend/sunflower_radio/` and the built `web/out/` UI
- Add the rotary-encoder overlay to `/boot/firmware/config.txt`
- Enable and start `sunflower-radio.service` (replaces the legacy `dabboard.service`)

The web UI works right away. **Reboot once after the first install** so the
rotary-encoder overlay is loaded and the knob works:

    sudo reboot

The helper scripts (`tools/deploy`, `restart`, `logs`, `smoke`) reach the Pi
via `pi@raspberrypi.local` by default. To use your own SSH target, copy the
template and fill it in (the file is gitignored):

    cp tools/pi.env.example tools/pi.env

`tools/network-setup` reads the WiFi connection names from the same file, so
create it on the Pi too before running it there.

To rebuild and redeploy after code changes:

    npm --prefix web run build   # rebuild the static UI
    tools/deploy                 # rsync to the Pi
    tools/restart                # restart the service


Usage
-----

**Physical knob**

- Turn: adjust volume
- Press once (short): switch to station-tuning mode
- Turn: change station
- Press again (short): switch back to volume mode
- **Hold ≥ 2 s (long press): trigger a full ensemble rescan** (same as the web
  Rescan button); audio resumes on the previously selected station when it
  completes

**Web UI**

Open the radio at its stable mDNS address on any network the Pi is on
(home or the hotspot fallback):

    http://raspberrypi.local

Replace `raspberrypi` with your Pi's hostname (run `hostname` on the Pi to see
it), or use `http://<pi-ip>/` if mDNS is unavailable on your device. The
sunflower dial, stepper, and volume slider all update live via SSE — changes
from the knob or another browser are reflected immediately on every client. For the WiFi
fallback + stable-address setup, run `sudo tools/network-setup` on the Pi.

**Station list**

Below the volume slider, a scrollable list shows every scanned station in
positional order with its scan-time signal quality: 5 signal bars, the
numeric FIC (0–100), and a secondary `rssi` reading. Marginal stations
(FIC below 50) are greyed but stay fully legible — nothing is hidden,
sorted, or auto-skipped. Tapping a row tunes it immediately.

**Live signal + now-playing**

Under the sunflower dial, a live gauge shows the currently-tuned station's
reception — 5 signal bars, the numeric FIC (0–100), and a secondary `rssi`
readout — refreshed about every 4 seconds while at least one browser is
connected. A now-playing line appears for stations that broadcast text and
hides when there is none. The live read only runs while someone is watching;
every tune is logged with its FIC/rssi even with no browser open, so the road
story is in `tools/logs` regardless.

**Rescan**

Press the Rescan button (or `POST /api/scan`) to scan all DAB+ frequencies.
The board is restarted during the scan (~30 s); audio resumes on the
previously selected station once the scan completes.


API
---

All endpoints are unversioned under `/api`:

| Method | Path            | Description                              |
|--------|-----------------|------------------------------------------|
| GET    | `/api/state`    | Current `{volume, station, advisory, signal, stationText}` |
| GET    | `/api/stations` | Station list `[{id, name, quality:{fic,rssi,valid}}]` |
| GET    | `/api/events`   | SSE stream of `state` events             |
| POST   | `/api/volume`   | `{volume: 0–100}` — set volume           |
| POST   | `/api/station`  | `{id}` — tune to station by id          |
| POST   | `/api/scan`     | Full ensemble rescan                     |

Error responses use `{error: {code, message}}` with standard HTTP status codes
(`400 bad_request`, `404 station_not_found`, `409 radio_busy`, `503 radio_unavailable`).


Repository Layout
-----------------

    pi-backend/    async Python service (FastAPI + rotary + radio_cli wrapper)
    web/           Next.js static-export UI
    tools/         install / deploy / check / smoke scripts


Development
-----------

    # Quality gate (run after any code change; pre-commit hook also runs --fast)
    tools/check

    # Scope to one component
    tools/check pi-backend
    tools/check web

    # Auto-fix lint/format issues
    tools/check --fix

    # Fast (no Playwright e2e) — what the pre-commit hook runs
    tools/check --fast

First-time setup wires the pre-commit hook:

    tools/setup
