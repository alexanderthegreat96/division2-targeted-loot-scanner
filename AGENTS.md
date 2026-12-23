# AGENTS.md

Guidance for AI agents and developers working on **div2-targeted-loot**. Read
this before changing code. For user-facing documentation see `README.md`.

## What this project is

A web tool that scans _The Division 2_ full-map screenshots, recognises which
in-game map they belong to, reads the **Targeted Loot** available at each
location, and stores that loot per day as JSON. A Go HTTP API fronts a Python
computer-vision sidecar.

```
Browser ──▶ Go API (:8080) ──▶ Python sidecar (:8820) ──▶ ScanEngine (OpenCV/numpy/PIL)
            auth · storage ·     FastAPI/uvicorn ·          localise (hybrid|SIFT)
            asset serving ·      /health gated on          + template matching
            embedded web UI      model readiness
```

## Repository layout

```
cmd/server/main.go          API entry point: config, wiring, routes
internal/
  config/   envparser/v3 config (process-env-first); typed getters
  auth/     single-user login, in-memory sessions, cookie (24h TTL)
  scanner/  HTTP client to the sidecar /scan/{city}
  loot/     daily loot storage (daily_loot_YYYY_MM_DD.json) + tests
  api/      HTTP handlers + requireAuth middleware
web/        go:embed static UI (login + drag-drop scan + results table)

sidecar/
  server.py             FastAPI/uvicorn app wrapping ScanEngine
  requirements.txt
  engine/               the scan engine (self-contained runtime)
    images.py           decode + validate the screenshot
    catalog.py          Catalog: asset library -> template bank
    profiles.py         Location, MapProfile, loaders (DC + city maps)
    alignment.py        Aligner + AlignmentConfig, color_mask, lift (SIFT path)
    localize.py         HybridLocalizer: ONNX detector + point-set registration
    kernels.py          masked NCC primitives (plain/masked/soft)
    scoring.py          extract_fields, score_location, decide (verdicts)
    engine.py           ScanEngine: detect() + scan() + _load_localizer()
    paths.py            shared filesystem locations
    data/               reference data (see "Data" below)
    calibration/        OFFLINE-ONLY authoring helpers; never imported at runtime
  models/               shipped ONNX localiser (best.onnx), committed
  ai_engine/            OFFLINE-ONLY localiser training/research; not in the image
  assets/division2/     vendored icon library (served at /assets/)

Dockerfile.api          static Go build, non-root runtime
Dockerfile.python       uvicorn sidecar
docker-compose.yml       name: div2-targeted-loot; api + sidecar
Makefile                lifecycle + local dev (see `make help`)
.project-root           marker used by envparser to find .env
```

## Prerequisites

- **Go** ≥ 1.26 (matches the `go` directive in `go.mod`).
- **Python** 3.12 with the sidecar deps installed (`sidecar/requirements.txt`).
  The Makefile's `PY` variable selects the interpreter — override it for your
  environment: `make sidecar-run PY=python`.
- For engine/CV work, a set of real full-map screenshots per map to use as the
  verification baseline (see below).

## Build / run / test

```
make help          # list everything
make build         # build the Go binary into bin/
make test          # go test ./...
make check         # fmt + vet + test

# local dev (two processes):
make sidecar-run   # uvicorn sidecar on 127.0.0.1:8820
make run           # Go API, pointed at the local sidecar

# docker stack:
make up            # docker compose up -d
make down          # stop + remove containers (keeps images/volumes)
make docker-scope  # read-only: what this project owns
make docker-purge  # down + images + the loot-data volume (DESTRUCTIVE)
```

## ⚠️ The scan engine is numerically tuned — do not change CV math blindly

`sidecar/engine/` is empirically-calibrated computer vision. SIFT alignment
thresholds, the masked NCC in `kernels.py`, percentile strength scaling, the
`rules.json` verdict thresholds, and the saved `*.npz` reference descriptors
are all tuned together. **Changing any arithmetic can silently flip scan
verdicts** (candidate / review / ambiguous / unknown) without an obvious error.

Before touching scoring/alignment:

1. Capture a **golden baseline** — run every screenshot through the current
   engine with both its explicit city and `auto`, recording `map`, the
   transform `matrix`, `dimensions`, and each location's `status`/`score`/`margin`.
2. Make the change.
3. Diff against the baseline. Require **equal-or-better verdicts**. Investigate
   any difference.

This is how the V18+V19 merge into `engine/` was validated (44/44 records
bit-identical) and how the parallel auto-detect was proven safe.

Design history: the engine unified two historical copies (`V18` = D.C. only,
`V19` = the other maps) into one path. D.C. is now just another `MapProfile`;
per-map differences (green-channel mode, correlation mode, masking obstacles,
Pentagon soft-weights, alignment params) are declared as **data on the
Location/MapProfile**, not branches.

**The learned localiser changes *localisation* only, never *identity*.** The
hybrid (`localize.py`) swaps SIFT alignment for detector+registration, but the
canonical view, the template bank, the scorer, and `rules.json` are untouched —
so a hybrid scan must match a SIFT scan on shots both handle (verified ~parity
on the anchor). Keep it that way: don't make loot identity depend on the model.
`localize.py` is the single production source; the `ai_engine/` scripts
re-export it (and are training-only — never imported by the server).

**Tuning `rules.json`.** It's data, but it's still calibrated — validate against
the baseline. A useful invariant: easing a `clear` fallback (or adding one) can
only *add* `candidate`s, never break an existing one, so it's a safe lever;
lowering `score`/`margin` can surface wrong confident answers. Measure exactly
which locations a change flips across all sample shots (and check for
regressions) before committing. Boundary cases are pinned in
`sidecar/tests/test_engine.py::RulesTest`. User-facing docs for the schema,
localiser toggle, and loot authoring live in `README.md`.

## Scanning pipeline (how a scan works)

1. **Decode + validate** (`images.py`): single frame, 16:9 up to 32:9 (ultrawide centre-cropped to 16:9), ≥1280×720 after crop, ≤25 MiB,
   ≤9.5 MP. User-facing error messages on rejection.
2. **Localise** → canonical 2048×1152 view. Two interchangeable paths feed the
   **same** scorer and produce the **same** result shape:
   - **Hybrid** (`localize.py`, default): ONNX marker detector → point-set
     registration fits the map layout → warp. Robust to dim/off-resolution;
     recognises shots SIFT rejects. Toggled by `HYBRID_MODEL` (see Config).
   - **SIFT** (`alignment.py`): features → match reference landmarks → north-up
     similarity transform → warp. D.C. strict/single-scale; city maps retry
     zoom levels, mask out loot icons (`color_mask`), Central Park brightens
     dim blocks for geometry only.
   - **Ultrawide** (`images.is_ultrawide`): first the flat localisers, accepted
     only at reference geometry (`ScanEngine._near_reference`) - the zoomed-in city
     maps stay flat. Otherwise **Tilt** (`tilt.py`): the camera tilts while a
     location is selected (hovered); one shared tilt, per-shot zoom + shift. Homography seeded from SIFT + the calibrated
     `TILT[city].prior`, refined on detector markers (shift vote, zoom + shift
     fit, then full RANSAC refit), shape-checked against `TILT[city]` bounds. Area loot is
     scored on the flattened view; activities on the unwarped view at the
     projected spot (they are upright billboards). Cities accept 2 markers but must explain `min_explained` of the detections.
3. **Detect** (`auto`, `engine.py`): for SIFT, every map's alignment is attempted
   **in parallel** (OpenCV releases the GIL) and a **unique** match is required,
   else the shot is rejected — a correctness property, don't weaken it. For the
   hybrid, registration fits every map's layout to the detected markers and picks
   the best (needs ≥ `MIN_INLIERS`).
4. **Score** each `Location` (`scoring.py`): extract a 2-channel (white/green)
   48×48 patch → masked normalized cross-correlation against the template bank
   → percentile strength scaling → top-3 → `decide()` verdict.
5. **Result**: per-marker `{location, status, score, margin, top[]}` where
   `top[0]` carries the loot `name`/`group`/`item_id`/`asset` (icon URL).

## Config (envparser/v3)

`internal/config` uses `github.com/alexanderthegreat96/envparser/v3` (the
owner's own lib). The pattern mirrors the sibling `isac-division2-api-go` repo:

- `Load()` tries root-marker discovery (`.project-root`/`go.mod`) → `./.env` →
  an empty parser (container case; no error).
- `resolve()` precedence is **process env → `.env` file → default**, so
  docker-compose `environment:`/`env_file:` overrides win (compose's own rule).
- Typed getters: `ListenAddr`, `SidecarAddr`, `Username`, `Password`,
  `DataDir`, `AssetsDir`.

Keys: `DIV2_HOST`, `DIV2_PORT`, `DIV2_USERNAME`, `DIV2_PASSWORD`
(optional `ENC(...)` + `DIV2_SECRET_KEY`), `DIV2_DATA_DIR`, `DIV2_ASSETS_DIR`.
The sidecar address is **stack-internal** (`DIV2_SIDECAR_ADDR`, default
`sidecar:8820`) — set by compose, not a user-facing knob.

`HYBRID_MODEL` is read by the **Python sidecar** (not the Go config): path to
the ONNX localiser. Unset → the shipped `sidecar/models/best.onnx` is used if
present (hybrid on by default); empty → classic SIFT. In compose it comes from
`.env` as `${HYBRID_MODEL-/app/models/best.onnx}` (single-dash, so an empty
value disables it). `onnxruntime` is an optional dep; a missing model or missing
`onnxruntime` logs and degrades to SIFT.

## Data

`sidecar/engine/data/` is read-only at runtime (loaded once at startup):

| File                                                    | Purpose                                      |
| ------------------------------------------------------- | -------------------------------------------- |
| `positions.json`, `excluded.json`                       | D.C. location + exclusion coords (2048×1152) |
| `rules.json`, `labels.json`, `aliases.json`             | verdict thresholds, icon naming              |
| `landmarks.npz`                                         | D.C. reference SIFT descriptors              |
| `new-york.json` / `brooklyn.json` / `central-park.json` | city layouts (2560×1440)                     |
| `*.npz` (per city)                                      | per-map reference SIFT descriptors           |

Icon assets are vendored under `sidecar/assets/division2/`.

**Location names:** districts and D.C. carry real names; Brooklyn/Central Park
missions use their `suggested` label; New York mission names were filled in by
position from in-game screenshots. Unnamed missions fall back to "Mission N".
See `sidecar/engine/calibration/README.md` for how the `*.npz` are regenerated
(it happens in the external authoring repo, not here).

## Daily loot storage

`internal/loot` distills each successful scan and writes it to
`<DIV2_DATA_DIR>/daily_loot_YYYY_MM_DD.json` (UTC date) under the map key
(`ny`/`bk`/`dc`/`cp`). Scanning the same map again the same day overwrites that
entry, so the file accumulates all scanned areas for the day. `GET /api/loot`
returns the newest file (filenames sort chronologically). Within a map,
`locations` is keyed by the **human-readable location name**, with the in-game
`marker` preserved inside each entry.

## Conventions

- House style follows a stable, well tested project and we utilize:
  compose `name:`, `container_name`, `env_file`+`environment`, healthchecks on
  both services, `restart: unless-stopped`, static `CGO_ENABLED=0` Go build
  with `-ldflags "-X main.version=..."`, non-root runtime, Makefile with
  `docker-scope`/`docker-clean`/`docker-purge`.
- Keep the sidecar `/health` 503 until the engine loads — compose and the Go
  client gate on it.
- Run `make check` before considering Go work done. Keep the engine verified
  against a baseline before considering CV work done.
