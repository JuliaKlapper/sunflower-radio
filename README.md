Sunflower Radio
===============

[![CI](https://github.com/JuliaKlapper/sunflower-radio/actions/workflows/ci.yml/badge.svg)](https://github.com/JuliaKlapper/sunflower-radio/actions/workflows/ci.yml)

A DAB+ radio controller for the Raspberry Pi, using the DAB+-receiver board
from uGreen. A single async Python service owns the proprietary `radio_cli`
board, the rotary encoder, and a FastAPI HTTP+SSE API; a statically-exported
Next.js UI (served by the same process) and the physical knob are both
first-class control surfaces that converge in real time via server-authoritative
Server-Sent Events.

Sunflower Radio grew out of [simple-dab-radio](https://github.com/bablokb/simple-dab-radio)
by Bernhard Bablok; see [Acknowledgements](#acknowledgements).

<img src="screenshots/phone-dial.png" alt="The web UI on an iPhone: the petal dial with signal and volume, and the station list" width="260"> <img src="screenshots/phone-on-air.png" alt="The web UI on an iPhone: a news text on air with a link to listen again in ARD Sounds" width="260">

*Added to the home screen. Left: the dial with the live signal and the volume.
Right: a news text on air, with a link to listen again.*

![The web UI on a computer: the dial, a song with cover and a short artist bio from Wikipedia, and the station list with the playing station highlighted](screenshots/desktop.png)

*On a computer, the dial and the station list sit side by side. The page glows in the
colour of the station. For a song, the card adds the cover, album, year and a short
artist bio from Wikipedia; the text on air also shows under the station in the list.*


| Light | Dark |
|-------|------|
| <img src="screenshots/phone-light.png" alt="The web UI on an iPhone in the light theme: the petal dial, a song with its cover, album and year, and the station list" width="260"> | <img src="screenshots/phone-dark.png" alt="The same screen in the dark theme" width="260"> |

*On an iPhone, the same song in the light and the dark theme. The button at the top
right switches between them. The card shows the cover, album and year of the song on
air.*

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
- Turn: change station (the display follows each click; the radio tunes once
  the knob rests for a moment)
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
dial, the upright volume slider beside it, and the now-playing card all update live via SSE; changes
from the knob or another browser are reflected immediately on every client. For the WiFi
fallback + stable-address setup, run `sudo tools/network-setup` on the Pi.

When the home WiFi goes down, the Pi joins the hotspot; the radio keeps playing
meanwhile. It does **not** switch back by itself when the home WiFi returns: it
stays on the hotspot until you switch the hotspot off, restart the Pi, or run
`sudo nmcli con up <home-connection>` on it.

**As an app on the phone or computer**

The web UI also works like an app, without the browser's address bar:

- **iPhone:** open the radio in Safari, tap Share → **Add to Home Screen**, and
  keep **Open as Web App** switched on.
- **Android:** open it in Chrome and choose **Add to Home screen** from the menu.
- **Mac or PC (Chrome):** menu ⋮ → **Cast, save, and share** → **Install page as
  app…**. The radio opens in its own window and can stay in the Dock or taskbar.

It shows up as **Sunflower** with the petal icon:

<img src="screenshots/home-screen-icon.png" alt="The Sunflower app icon on the iPhone home screen: a ring of rainbow petals around a pink centre" width="70">

It opens like the screenshots above and needs the Pi on the same network: there
is no offline mode, since the radio itself lives on the Pi.

The page uses a dark "night bloom" look. Each station is a petal in a round
dial, coloured around the rainbow. The petal you are listening to is
highlighted and the page glows in its colour. Hover a petal to see the
station name, or tap it to tune. The station number in the middle of the dial
is the station number, starting at 01. Back and next buttons under the dial step
through the stations and show `NN / total`.

**Station list**

Next to the dial (below it on a narrow screen), a scrollable list shows every
scanned station in positional order with its station number and signal bars.
Hover a row to see its FIC (0-100) and `rssi` numbers in a tooltip. These are
the scan-time values. Marginal stations (FIC below 50) are greyed but stay fully
legible; nothing is hidden, sorted, or auto-skipped. Tapping a row tunes it
immediately. The Rescan button sits in the list header.

**Live signal + now-playing**

Under the dial, the now-playing card shows the text the station is
broadcasting. Left of the dial, reception is shown as `SIG NN` (the FIC,
0-100); hover it to see the `rssi`. It refreshes about every 4 seconds while at least one browser is connected. The
live read only runs while someone is watching; every tune is logged with its
FIC/rssi even with no browser open, so the road story is in `tools/logs`
regardless.

When the text looks like a song ("Artist - Title"), the card tries to find the
cover art, album, year and a short artist bio. When no song is found (a show
or any other text), the card shows the text plainly with a "listen again"
link that searches ARD Sounds (German public stations), ORF Sound (Austrian
stations), or otherwise runs a DuckDuckGo web search. Songs do not get this
link.

These lookups go from your browser directly to iTunes Search and English
Wikipedia. Nothing goes through the Pi. Without internet access the card just
shows the station text, with no covers, no bio and no errors.

"Earlier on <station>" lists the last few different texts (up to 5). The Pi
keeps them in memory, so every browser sees the same list. The list is
cleared when you change station or rescan.

**Rescan**

Press the Rescan button (or `POST /api/scan`) to scan all DAB+ frequencies.
The board is restarted during the scan (~30 s); audio resumes on the
previously selected station once the scan completes.


How it stays safe
-----------------

Sunflower Radio is made for a home network.

- **There is no login.** The service listens on port 80 of every network the Pi is
  on, and everyone on that network can change the station, the volume, or start a
  scan. Keep it on your home network and never forward its port to the internet.
- **The Pi sends nothing to the internet.** The cover, album, year and artist bio
  are looked up by your browser, directly at iTunes Search and English Wikipedia.
  The "listen again" links open ARD Sounds, ORF Sound or DuckDuckGo only when you
  click them. Without internet access the card shows just the station text.
- **It keeps little.** The station list (`~/stations.json`), the last station and
  volume (`~/.sunflower-radio.json`), and a log in the system journal. "Earlier on"
  lives in memory only and is gone after a restart.
- **It runs as root,** because it owns port 80 and the radio board. The installer
  puts it in `/opt/sunflower-radio` with its own Python environment.


API
---

All endpoints are unversioned under `/api`:

| Method | Path            | Description                              |
|--------|-----------------|------------------------------------------|
| GET    | `/api/state`    | Current `{volume, station, advisory, signal, stationText, recentTexts}` |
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
    files/         the systemd service the installer copies to /etc
    .github/       CI, release and Dependabot workflows
    screenshots/   the images in this README
    CHANGELOG.md   what changed in each version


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


Status
------

Working. Sunflower Radio runs on a Raspberry Pi Zero 2 W with the uGreen board;
the knob, the web UI on phones and computers, the rescan and the WiFi fallback to a
phone hotspot (while playing and at boot) were tried on the real device. The tests
(pytest, vitest, Playwright) run against a fake `radio_cli`, in CI on every change.
[CHANGELOG.md](CHANGELOG.md) lists what changed in each version.


How it was built
----------------

Sunflower Radio was built with the help of [Claude Code](https://claude.com/claude-code).


Acknowledgements
----------------

Sunflower Radio started as a fork of
[simple-dab-radio](https://github.com/bablokb/simple-dab-radio) by Bernhard Bablok.
His project showed how to drive uGreen's DAB+ board with `radio_cli` and a rotary
encoder: the hardware list and the wiring above, the knob that switches between
volume and station, how to read the station list from a scan, and the shape of the
installer all come from it. The code has since been rewritten, but it would not exist
without his work. Thank you, Bernhard.


License
-------

Copyright © 2026 Julia Klapper.

Parts of the installer, the station-list parsing and the knob decoding are based on
[simple-dab-radio](https://github.com/bablokb/simple-dab-radio) by Bernhard Bablok
(2020–2022). Released under the GNU General Public License v3.0, see [LICENSE](LICENSE).
