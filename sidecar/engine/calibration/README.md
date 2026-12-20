# Calibration & data provenance

The runtime engine (`engine/`) is **read-only** with respect to its data: at
startup it loads the pre-built files in `engine/data/` and never regenerates
them. This directory documents where that data comes from and holds the
offline authoring logic that this repo can own by itself.

## What lives in `engine/data/`

| File | Produced by | Notes |
|------|-------------|-------|
| `positions.json`, `excluded.json` | hand-authored | D.C. location + exclusion coordinates (2048×1152 view space) |
| `rules.json`, `labels.json`, `aliases.json` | hand-authored | per-group thresholds and icon naming |
| `landmarks.npz` | D.C. landmark build (see below) | reference SIFT descriptors, overlay-off |
| `new-york.json`, `brooklyn.json`, `central-park.json` | hand-authored | per-city layouts (2560×1440 screenshot space) |
| `new-york.npz`, `brooklyn.npz`, `central-park.npz` | per-city calibration build | reference SIFT descriptors per map |
| `lock.npz` | ProtoTrack mission lock calibration | greyscale template and foreground mask |
| `division2-assets.json` + icon files | game asset export | vendored under `sidecar/assets/division2` |

## Regenerating the reference descriptors (`*.npz`)

The current references come from ProtoTrack's online scanner, contributed
by laurojillian. The sidecar only needs the checked-in JSON and NPZ files.
Original screenshots and calibration caches stay outside the distribution.

- Washington, D.C. retains the original 1,705 overlay-off SIFT landmarks.
- For New York (1,831), Brooklyn (3,877) and Central Park (3,347), align the
  reference frames to 2048 × 1152, mask HUD and marker positions, apply
  `alignment.local_contrast` to greyscale and extract SIFT features at
  half resolution. Combine points and descriptors from three in-game
  lighting conditions in the same coordinate system. Plain greyscale
  city descriptors are incompatible with this preprocessing.
- `lock.calibrate_lock` averages three aligned crops of the locked Manning
  National Zoo marker. Save its `template` and `mask` arrays in `lock.npz`.
  Only the lock pixels are excluded from scoring.

After copying new data in, re-run the verification harness (compare scan
output against a captured baseline) before shipping.

## What this directory owns

- `dc_profile.py` — derives the D.C. map layout (with label offsets, for the
  review UI) from `positions.json`. Self-contained and runnable from this repo.
