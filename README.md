# div2-targeted-loot

Scan *Tom Clancy's The Division 2* full-map screenshots and get the **Targeted
Loot** available at every location — automatically recognising which map the
screenshot is from — then store that loot per day as JSON you can serve over an
API.

Upload a screenshot of the in-game map (with Target Loot shown). The system
recognises the area (Washington D.C., New York, Brooklyn, or Central Park),
reads the loot icon at each mission and district, and records it under that
day's file so you always have the latest targeted loot on hand — complete with
the loot icon images.

---

## Contents

- [How it works](#how-it-works)
- [Architecture](#architecture)
- [Quick start (Docker)](#quick-start-docker)
- [Local development](#local-development)
- [Configuration](#configuration)
- [API reference](#api-reference)
- [Daily loot storage format](#daily-loot-storage-format)
- [Maps & locations](#maps--locations)
- [The scan engine](#the-scan-engine)
- [Project layout](#project-layout)
- [Make targets](#make-targets)
- [Tech stack](#tech-stack)

---

## How it works

1. You upload a full-map screenshot (any of the four maps, at the normal map
   zoom, with **Target Loot** enabled).
2. The **Go API** forwards the image to the **Python sidecar**.
3. The sidecar's **scan engine** recognises the map geometrically (SIFT feature
   matching against reference landmarks), warps it into a canonical frame, and
   reads the loot icon at every mission and district by template-matching
   against the full Division 2 icon library.
4. Each location gets a verdict — `candidate` (confident), `review` (usable but
   flagged), `ambiguous` (near-identical icons), or `unknown` (too weak) — plus
   the loot name and its **icon asset URL**.
5. The API stores the result in `daily_loot_YYYY_MM_DD.json`, keyed by the
   human-readable location name, and serves it back via `GET /api/loot`.

Scanning each map once a day builds up a single file with that day's loot for
every area.

## Architecture

```
          ┌───────────────┐      ┌────────────────────┐      ┌──────────────────────┐
Browser ─▶│  Go API :8080 │ ───▶ │ Python sidecar :8820│ ───▶ │ ScanEngine           │
          │               │ HTTP │  FastAPI / uvicorn  │      │ OpenCV · numpy · PIL │
          │ • auth        │      │  POST /scan/{city}  │      │ • SIFT alignment     │
          │ • /api/scan   │◀──── │  GET  /health       │◀──── │ • masked NCC match   │
          │ • /api/loot   │ JSON │  (503 until loaded) │      │ • per-map profiles   │
          │ • daily store │      └────────────────────┘      └──────────────────────┘
          │ • /assets/... │
          │ • embedded UI │
          └───────────────┘
```

Two services:

- **`api`** (Go) — login/sessions, the scan endpoint, daily loot storage,
  serving the loot icon images, and an embedded web UI.
- **`sidecar`** (Python) — a FastAPI/uvicorn service wrapping the computer-vision
  engine. Internal to the stack; the API is its only caller. Its `/health` stays
  `503` until the models finish loading, so the API only talks to a scanner that
  is actually ready.

## Quick start (Docker)

Requires Docker with Compose v2.

```bash
# optional: set credentials (otherwise defaults to admin / changeme)
cp .env.example .env && $EDITOR .env

make up            # build + start the stack in the background
make logs          # follow logs
```

Open <http://localhost:8080>, log in, and drag a screenshot onto the page.

```bash
make down          # stop and remove containers (keeps data + images)
make docker-purge  # also delete built images and the stored-loot volume
```

The stored daily-loot JSON lives in the `loot-data` named volume; loot icon
images are served from the vendored asset library mounted read-only.

## Local development

Two processes: the Python sidecar and the Go API.

```bash
# 1. the scan sidecar (loads OpenCV models; needs the Python deps installed)
make sidecar-run          # uvicorn on 127.0.0.1:8820

# 2. the Go API (points DIV2_SIDECAR_ADDR at the local sidecar for you)
make run                  # http://localhost:8080
```

Python dependencies (for the sidecar) are in `sidecar/requirements.txt`:
`numpy`, `pillow`, `opencv-python-headless`, `resvg-py`, `fastapi`,
`uvicorn[standard]`. The Makefile's `PY` variable points at the interpreter to
use; override it for your environment:

```bash
make sidecar-run PY=python
```

Go tooling:

```bash
make build    # -> bin/div2-api
make test     # go test ./...
make check    # fmt + vet + test
```

## Configuration

Settings are read via [`envparser/v3`] from a `.env` file at the project root
(discovered via the `.project-root` marker), with **process-environment
overrides taking precedence** — so `docker-compose` `environment:`/`env_file:`
values win, and any key can be overridden for a single run. Missing keys fall
back to the defaults below, so the server always starts.

| Variable | Default | Description |
|----------|---------|-------------|
| `DIV2_HOST` | `0.0.0.0` | API bind host |
| `DIV2_PORT` | `8080` | API bind port |
| `DIV2_USERNAME` | `admin` | Login user |
| `DIV2_PASSWORD` | `changeme` | Login (master) password |
| `DIV2_SECRET_KEY` | *(unset)* | If set, `DIV2_PASSWORD` is read as an `ENC(...)` value and decrypted with this key |
| `DIV2_DATA_DIR` | `data` | Where `daily_loot_*.json` files are written |
| `DIV2_ASSETS_DIR` | `sidecar/assets` | Root for `/assets/` icon serving |

The scan sidecar's address is **stack-internal** and not a user-facing setting:
it defaults to the compose service name `sidecar:8820`. Override it only for
local dev via the `DIV2_SIDECAR_ADDR` environment variable (the `make run`
target does this automatically).

[`envparser/v3`]: https://pkg.go.dev/github.com/alexanderthegreat96/envparser/v3

## API reference

All responses are JSON. Scanning and loot endpoints require a session cookie
obtained from `/api/login`.

### `POST /api/login`
```json
{ "username": "admin", "password": "changeme" }
```
Sets an `HttpOnly` `session` cookie (24h). `401` on bad credentials.

### `POST /api/logout`
Clears the session.

### `POST /api/scan?map=<city>`  *(auth)*
Body: raw image bytes (`Content-Type: application/octet-stream` or the image
type). `map` is one of `auto` (default), `dc`, `ny`, `bk`, `cp`. Up to ~25 MiB.

On success returns the scan result **and** stores it under today's file. On a
bad/unrecognised image returns `422` with a message.

```json
{
  "map": "ny",
  "imageHash": "27d86e9…",
  "dimensions": [3840, 2160],
  "matrix": [[1,0,0],[0,1,0]],
  "elapsedMs": 2532,
  "results": {
    "A": { "location": "Civic Center", "status": "candidate", "score": 0.955,
           "margin": 0.12,
           "top": [ { "item_id": "corestrength", "name": "Core Strength",
                      "group": "gearsets",
                      "asset": "/assets/division2/gearsets/corestrength.png",
                      "score": 0.955 } ] }
  }
}
```

### `GET /api/loot[?map=<city>]`  *(auth)*
Returns the newest day's stored loot (all maps), or just one map with `?map=`.
See the format below.

### `GET /api/health`
`200` if the sidecar is ready, `503` otherwise.

### `GET /assets/division2/<group>/<icon>.png`
The loot icon images referenced by `asset` URLs in results.

### `GET /`
The embedded web UI (login + drag-and-drop scanning + results table).

## Daily loot storage format

Each successful scan is distilled and written to
`<DIV2_DATA_DIR>/daily_loot_YYYY_MM_DD.json` (UTC date), under the map key.
Re-scanning a map the same day overwrites that map's entry. `GET /api/loot`
always returns the newest file.

Within a map, `locations` is keyed by the **human-readable location name**
(the in-game `marker` is preserved inside each entry):

```json
{
  "date": "2026-12-18",
  "updated": "2026-12-18T20:02:48Z",
  "maps": {
    "ny": {
      "map": "ny",
      "name": "New York",
      "scannedAt": "2026-12-18T20:02:48Z",
      "imageHash": "27d86e9…",
      "locations": {
        "The Tombs":    { "marker": "1", "status": "candidate", "loot": "Gear Mods",
                          "itemId": "gearmod", "group": "gear",
                          "asset": "/assets/division2/gear/gearmod.png", "score": 0.955 },
        "Civic Center": { "marker": "A", "status": "candidate", "loot": "Core Strength",
                          "itemId": "corestrength", "group": "gearsets",
                          "asset": "/assets/division2/gearsets/corestrength.png", "score": 0.955 }
      }
    }
  }
}
```

## Maps & locations

| Code | Map | Missions | Districts |
|------|-----|----------|-----------|
| `dc` | Washington, D.C. | 26 | 14 (incl. Dark Zones) |
| `ny` | New York | 5 | 4 |
| `bk` | Brooklyn | 7 | 2 |
| `cp` | Central Park | 7 | 2 |

Each location is named: D.C. and all districts use their real in-game names;
Brooklyn/Central Park missions use their catalogued/suggested names; New York
mission names (The Tombs, Stranded Tanker, Pathway Park, Wall Street, Liberty
Island) were mapped from in-game screenshots.

## The scan engine

The engine (`sidecar/engine/`) is self-contained — reference data and the icon
library ship with it. A scan is:

1. **Decode & validate** — single-frame 16:9, ≥1280×720, ≤25 MiB.
2. **Align** — SIFT features matched to the map's reference landmarks, fit to a
   north-up similarity transform, warped into a 2048×1152 canonical view. D.C.
   is strict and single-scale; the city maps retry across zoom levels and mask
   loot icons out of the geometry.
3. **Detect** (for `auto`) — all four maps' alignments are tried in parallel and
   a **unique** match is required, so off-zoom or cropped shots are rejected
   rather than guessed.
4. **Score** — each location's patch is template-matched (masked normalized
   cross-correlation) against the icon bank, scaled by local contrast, ranked,
   and turned into a verdict.

> ⚠️ The engine is empirically calibrated. Its thresholds and reference
> descriptors are tuned together; changing the math can silently alter results.
> See `AGENTS.md` for the baseline-verification workflow before modifying it.

Reference descriptors (`*.npz`) are produced by an offline calibration process
documented in `sidecar/engine/calibration/README.md`.

## Project layout

```
cmd/server/            Go API entry point
internal/
  config/              envparser/v3 settings (process-env-first)
  auth/                login, sessions
  scanner/             HTTP client to the sidecar
  loot/                daily loot storage (+ tests)
  api/                 HTTP handlers
web/                   embedded static web UI
sidecar/
  server.py            FastAPI/uvicorn app
  engine/              the scan engine (images, catalog, profiles,
                       alignment, kernels, scoring, engine)
    data/              reference data (landmarks, layouts, thresholds)
    calibration/       offline authoring helpers (not used at runtime)
  assets/division2/    vendored loot icon library
Dockerfile.api         static Go build
Dockerfile.python      uvicorn sidecar
docker-compose.yml
Makefile
```

## Make targets

Run `make help` for the full list. Highlights:

| Target | What it does |
|--------|--------------|
| `make up` / `down` / `restart` | Start / stop / restart the Docker stack |
| `make logs` / `ps` / `console` | Follow logs / status / shell into the api |
| `make docker-scope` | Read-only: list what this compose project owns |
| `make docker-clean` / `docker-purge` | Remove images (and, for purge, the loot volume) |
| `make run` / `sidecar-run` | Run the API / sidecar locally |
| `make build` / `test` / `check` | Build the binary / test / fmt+vet+test |

## Tech stack

- **Go** 1.26 — HTTP API (stdlib `net/http`), `go:embed` web UI, session auth,
  JSON storage, static asset serving. Config via
  [`envparser/v3`](https://pkg.go.dev/github.com/alexanderthegreat96/envparser/v3).
- **Python 3.12** — FastAPI + uvicorn sidecar; OpenCV, numpy, Pillow, resvg-py
  for the computer-vision engine (SIFT alignment + masked NCC template matching).
- **Docker Compose** — two services on an internal network, healthchecks,
  persistent loot volume.
