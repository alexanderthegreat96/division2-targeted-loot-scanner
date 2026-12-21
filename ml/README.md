# ML — hybrid marker detector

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
| D | Integrate behind a flag; benchmark vs the CV engine | ✅ wired (`engine.localize`, 98% on-map parity); benchmark + off-map pending |

## Phase D — the localiser, behind a flag

The detector + registration now live in the sidecar as `engine.localize`
(single source of truth; the `detect.py` / `registration.py` here re-export it).
Registration produces the canonical 2048×1152 view that SIFT used to, so the
**existing scorer is unchanged** — identity stays a non-learned template match.

Enable it by pointing `HYBRID_MODEL` at the ONNX detector:

```bash
HYBRID_MODEL=ml/results/best.onnx python sidecar/server.py
```

Unset, the engine runs on SIFT exactly as before. On the 40/40 D.C. anchor the
localiser hits **39/40 top-1 parity** with the CV engine (the one miss is a
0.005 near-tie), and it recognises dim / off-resolution shots SIFT fails
outright. Still open: off-map markers at 1080p (the crop path in `ml/hybrid.py`)
and a full benchmark sweep vs CV.

## Phase A — build the dataset (local, no GPU)

```bash
python ml/build_dataset.py        # reads sample_screenshots/, writes ml/dataset/
```

It labels markers from the current engine's alignment and **drops any marker the
engine scores near-zero** (that's exactly the mis-placed off-map / empty case),
so labels stay clean. Classes: `0 mission`, `1 district`. Check
`ml/dataset/_verify_dc.jpg` — the boxes must sit on the markers.

> We can only auto-label shots the current engine recognises. The very-dim shots
> it can't align are simply absent from the training set; the detector should
> still generalise to them from the lighting it does see (+ HSV augmentation).

## Phase B — train (Colab / Kaggle GPU)

```bash
# zip ml/dataset and upload it, then on the GPU runtime:
pip install ultralytics
python ml/train_detector.py       # -> runs/loot_marker/weights/best.onnx
```

`best.onnx` is the nano detector, run CPU-only in the sidecar via `onnxruntime`.

## Notes

- Boxes are normalised to the 2048×1152 view, so they're resolution-independent
  for on-map markers.
- `imgsz=1280` — markers are small in a 4K frame.
- `ml/dataset/`, `*.zip` and `runs/` are gitignored (data/artifacts, not source).
