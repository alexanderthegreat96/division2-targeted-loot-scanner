"""Phase D — the full hybrid scan: detector -> registration -> template matcher.

Localisation is learned (detector); identity is NOT (NCC against the same
template bank), so new loot stays a file-drop. The icon is cropped from the
DETECTION box, which is why this is resolution-independent and handles off-map
markers — no fixed coordinates, no map warp.
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
from PIL import Image

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "ml"))
sys.path.insert(0, str(REPO / "sidecar"))
from detect import Detector  # noqa: E402
from registration import register  # noqa: E402
from engine.kernels import plain_corr  # noqa: E402
from engine.profiles import AREA_LOOT  # noqa: E402

PATCH_FACTOR = 0.95  # crop extent vs the detection box (swept: 0.95 best for parity)


def _channels(patch: Image.Image, suppress_cyan: bool) -> np.ndarray:
    r, g, b = np.asarray(patch, np.float32).transpose(2, 0, 1)
    light = np.minimum(np.minimum(r, g), b)
    white = np.clip(light - np.percentile(light, 55) - 10, 0, 195)
    contrast = g - 0.72 * r - 0.28 * b - 12
    green = np.clip(np.minimum(contrast, 2 * (g - b)), 0, 180) if suppress_cyan else np.clip(contrast, 0, 180)
    return np.stack([white, green])


def identify(img: Image.Image, det, loc, catalog):
    """Match one detection's icon against the template bank. Returns top-1
    (name, item_id, score)."""
    cx, cy, w, h = det[:4]
    half = max(w, h) * 0.5 * PATCH_FACTOR
    patch = img.resize((48, 48), Image.Resampling.BICUBIC, box=(cx - half, cy - half, cx + half, cy + half))
    ch = _channels(patch, loc.suppress_cyan)
    raw = np.lib.stride_tricks.sliding_window_view(ch, (40, 40), axis=(1, 2)).reshape(162, 1600)
    corr = plain_corr(raw, catalog.norm)
    scores = corr.reshape(2, 81, len(catalog), -1).max(axis=(1, 3))
    strength = np.percentile(ch[:, 5:-5, 5:-5].reshape(2, -1), 96, axis=1)
    area = loc.role == AREA_LOOT
    scores *= np.clip(strength[:, None] / (28 if area else 75), 0, 1)
    scores = scores[catalog.color, np.arange(len(catalog))]
    i = int(np.argmax(scores))
    it = catalog.items[i]
    return it["name"], it["item_id"], round(float(np.clip(scores[i], 0, 1)), 4)


def hybrid_scan(image, detector: Detector, engine):
    """Returns (map_id, {location_name: (loot_name, item_id, score, marker)})."""
    dets, (W, H) = detector.detect(image)
    norm = [(cx / W, cy / H, cls) for cx, cy, w, h, cls, conf in dets]
    if not norm:
        return None, {}
    map_id, inliers, named, _ = register(norm, engine.profiles)
    loc_by_marker = {loc.marker: loc for loc in engine.profiles[map_id].locations}
    img = image if isinstance(image, Image.Image) else Image.open(image).convert("RGB")
    results = {}
    for j, (marker, name) in named.items():
        loc = loc_by_marker[marker]
        loot, item_id, score = identify(img, dets[j], loc, engine.catalog)
        results[name] = (loot, item_id, score, marker)
    return map_id, results


# --------------------------------------------------------------------------
# parity test: hybrid loot vs the CV engine on the 40/40 labelled anchor.
# --------------------------------------------------------------------------
if __name__ == "__main__":
    from engine import ScanEngine

    ANCHOR = Path(r"C:\Users\alexander\Downloads\Tom_Clancys_The_Division_22026-12-19-14-1-40.jpg")
    eng = ScanEngine()
    det = Detector(REPO / "ml" / "results" / "best.onnx")

    cv = eng.scan("dc", ANCHOR.read_bytes())
    cv_by_name = {v.get("location"): v["top"][0]["item_id"] for v in cv["results"].values()}

    map_id, hy = hybrid_scan(ANCHOR, det, eng)
    print(f"hybrid map: {map_id}   locations: {len(hy)}  (CV: {len(cv_by_name)})")
    agree = total = 0
    misses = []
    for name, cv_item in cv_by_name.items():
        total += 1
        hv = hy.get(name)
        if hv and hv[1] == cv_item:
            agree += 1
        else:
            misses.append((name, cv_item, hv[1] if hv else "(not found)", hv[2] if hv else 0))
    print(f"loot agreement with CV: {agree}/{total}  ({100*agree/total:.0f}%)")
    if misses:
        print("\ndisagreements (CV is ground-truth-correct here):")
        print(f"  {'location':<28} {'CV':<22} {'hybrid':<22} score")
        for name, c, h, s in misses:
            print(f"  {name[:28]:<28} {c:<22} {str(h):<22} {s}")
