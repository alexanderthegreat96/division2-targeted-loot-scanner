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
| `division2-assets.json` + icon files | game asset export | vendored under `sidecar/assets/division2` |

## Regenerating the reference descriptors (`*.npz`)

The descriptor-building and interactive map-review page generation live in the
**authoring repo** `div2-targeted-loot-scanner-py` (`global-target-loot/V18`
and `V19`), because they depend on inputs that are intentionally *not* shipped
with the sidecar:

- the overlay-off / overlay-on **calibration screenshots** per map,
- the D.C. control image `ProtoTrack-V17-Scanner/kontrolle.jpg`,
- the HTML review templates (`review.template.html`, `map_ui.js`, …),
- the PHP loot catalog used to cross-check mission names.

The calibration process, in short:

1. Capture a 2048×1152 overlay-off screenshot of each map.
2. Detect SIFT landmarks over the map area, masking out loot-marker and
   mission-marker discs so only stable building geometry is kept.
3. Save the keypoints + descriptors to `<map>.npz`.
4. Copy the resulting `.npz` (and any edited layout `.json`) into
   `sidecar/engine/data/`.

After copying new data in, re-run the verification harness (compare scan
output against a captured baseline) before shipping.

## What this directory owns

- `dc_profile.py` — derives the D.C. map layout (with label offsets, for the
  review UI) from `positions.json`. Self-contained and runnable from this repo.
