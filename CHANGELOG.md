# Changelog

All notable changes to **div2-targeted-loot** are documented here. The format is
loosely based on [Keep a Changelog](https://keepachangelog.com/).

## [Unreleased]

### Added

- **Ultrawide screenshots (all maps).** 21:9 to 32:9 shots are centre-cropped to
  the 16:9 HUD region. The zoomed-in city maps stay flat and scan as usual; the
  full D.C. map is drawn with a tilted camera at those widths, so
  `engine/tilt.py` locates it with a calibrated perspective fit refined on
  detector markers. Area loot is read from a flattened view, activities in place.
- **Learned localiser (hybrid scan path).** A YOLO marker detector
  (`sidecar/models/best.onnx`, CPU via `onnxruntime`) plus point-set
  registration now recognises the map and warps it into the canonical view —
  replacing SIFT alignment. It is robust to dim, off-resolution and zoomed
  screenshots that SIFT rejects outright, and reaches off-map markers the SIFT
  path missed. Loot identity is still a non-learned template match, so new loot
  never requires retraining. Production code in `sidecar/engine/localize.py`.
- **`HYBRID_MODEL` toggle.** Enabled by default when the shipped model is
  present; set `HYBRID_MODEL=` (empty) to force classic SIFT. Wired through
  `.env` / docker-compose; fails safe to SIFT if the model or `onnxruntime` is
  missing.
- **`sidecar/ai_engine/`** — the offline localiser pipeline (auto-label dataset,
  train on a GPU, export ONNX). Research/training only; not shipped in the image.
  The model weights (`best.onnx`, `best.pt`, metrics) are committed.
- **Dim-shot rescue for D.C. SIFT alignment** — a `local_contrast` fallback
  aligner recovers very dark D.C. screenshots.
- **Benchmark harness** (`sidecar/benchmark/`) for recognition/accuracy scoring
  against ground-truth labels.
- Documentation: README sections on the hybrid-vs-SIFT toggle, adding loot
  items & icons, and tuning `rules.json`; matching invariants in `AGENTS.md`.

### Changed

- **Verdict thresholds** (`rules.json`): trust clear-leader brand/gear-set reads.
  Eased the brandsets `clear` margin 0.18 → 0.12 and gave gearsets the same
  fallback (`score ≥ 0.62`, `margin ≥ 0.12`). Across the 59 sample shots this
  recovered 26 correct-but-gated reads with zero regressions; genuine close-calls
  stay gated.
- Refreshed the README `GET /api/loot` example with a current scan and the
  `candidate` vs `suggestion`/`warnings` schema.
