// The frozen `/api/*` wire contract. Volume is 0-100 (the Pi converts to
// the board's raw 0-63 internally); `srvid/compid/tune_idx` stay server-side.

// Scan-time signal quality: only the station list (`/api/stations` and the SSE
// `stations` event) populates it — the state snapshot's station stays `{id,name}`.
export interface Quality {
  fic: number;
  rssi: number;
  valid: boolean;
}

export interface Station {
  id: number;
  name: string;
  quality?: Quality;
}

export interface RecentText {
  text: string;
  // When the text was first seen: ISO 8601 with offset, seconds precision.
  at: string;
}

// Shape of `GET /api/state`, every command echo, and every SSE `state` event.
export interface RadioState {
  volume: number;
  station: Station | null;
  // Additive optional advisory: set when the persisted station was lost or
  // no stations are scanned; null when clear.
  advisory: string | null;
  // Live reception of the currently-tuned station, refreshed ~4 s while a
  // client is connected; null before the first read. `stationText` is the live
  // now-playing label, null when empty (the UI hides the line).
  signal: Quality | null;
  stationText: string | null;
  // Additive optional: up to 5 earlier now-playing texts of the current
  // station, newest first, excluding the current one.
  recentTexts?: RecentText[];
}

// A web build: `build` is unique per build (the comparison key), `version` is the
// readable `1.0.0 · a1b2c3d`. The SSE `version` event names the build the Pi serves.
export interface UiVersion {
  build: string;
  version: string;
}

// Structured error model: the UI branches on the stable `code`.
export interface ApiError {
  error: { code: string; message: string };
}
