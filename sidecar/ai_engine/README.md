# ai_engine — hybrid marker detector (learned localiser)

An experiment to make scanning robust to resolution, zoom, lighting and off-map
markers by replacing *fixed-coordinate sampling* with a learned **marker
detector**, while keeping the existing template matcher for loot identity (so
**new loot never requires retraining**).

## The hybrid

1. **Marker detector (the only learned part)** — finds every loot marker on the
   raw screenshot, at any resolution/position.
2. **Point-set registration (geometry, no ML)** — fit the detected marker set to
   each map's known layout → identifies the map, names each location, and
   absorbs resolution/zoom/off-map differences. Replaces the SIFT alignment.
3. **Loot identity (unchanged)** — crop each marker → NCC against the template
   bank. New loot is still a file-drop.

## Phases

| Phase | What | Status |
|-------|------|--------|
| A | Auto-label a YOLO dataset from the current engine (`build_dataset.py`) | ✅ done |
| B | Train the detector on a cloud GPU (`train_detector.py`) | ✅ done (mAP50 0.996 / mAP50-95 0.835) |
| C | Point-set registration (`registration.py`) | ✅ done (ICP; validated on synthetic detections) |
| D | Integrate into the sidecar; benchmark vs the CV engine | ✅ wired (`engine.localize`, on by default, 98% on-map parity); benchmark + off-map pending |

## Phase D — the localiser, on by default

The detector + registration live in the sidecar as `engine.localize` (single
source of truth; the `detect.py` / `registration.py` here re-export it).
Registration produces the canonical 2048×1152 view that SIFT used to, so the
**existing scorer is unchanged** — identity stays a non-learned template match.

It is **enabled by default**: the engine loads the shipped model at
`sidecar/models/best.onnx` whenever it is present, because the hybrid recognises
dim / off-resolution screenshots the classic SIFT aligner fails outright.
`HYBRID_MODEL` overrides the path; set it empty to force SIFT:

```bash
HYBRID_MODEL= python sidecar/server.py     # force classic SIFT alignment
```

On the 40/40 D.C. anchor the localiser hits **39/40 top-1 parity** with the CV
engine (the one miss is a 0.005 near-tie). Still open: off-map markers at 1080p
(the crop path in `hybrid.py`) and a full benchmark sweep vs CV.

## Phase A — build the dataset (local, no GPU)

```bash
python sidecar/ai_engine/build_dataset.py   # reads sample_screenshots/, writes dataset/
```

It labels markers from the current engine's alignment and **drops any marker the
engine scores near-zero** (that's exactly the mis-placed off-map / empty case),
so labels stay clean. Classes: `0 mission`, `1 district`. Check
`dataset/_verify_dc.jpg` — the boxes must sit on the markers.

> We can only auto-label shots the current engine recognises. The very-dim shots
> it can't align are simply absent from the training set; the detector should
> still generalise to them from the lighting it does see (+ HSV augmentation).

## Phase B — train (Colab / Kaggle GPU)

```bash
# zip the dataset and upload it, then on the GPU runtime:
pip install ultralytics
python train_detector.py          # -> runs/loot_marker/weights/best.onnx
```

The export (`best.onnx`) is promoted to `sidecar/models/best.onnx` — the nano
detector the sidecar runs CPU-only via `onnxruntime`. Training weights live in
`results/` (committed); `best.pt` is the source for re-export.

## Notes

- Boxes are normalised to the 2048×1152 view, so they're resolution-independent
  for on-map markers.
- `imgsz=1280` — markers are small in a 4K frame.
- `dataset/`, `*.zip` and `runs/` are gitignored (regenerable); `results/` and
  `sidecar/models/` are committed (model weights).
