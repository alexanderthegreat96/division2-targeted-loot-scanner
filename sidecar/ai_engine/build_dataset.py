"""Phase A — auto-label loot markers for the YOLO detector.

Runs the current (CV) engine over the sample screenshots and emits YOLO-format
detection labels: the engine's alignment tells us where each marker is, so we
get free, accurate boxes. Markers the engine scores near-zero (mis-placed
off-map / empty) are dropped so labels stay clean.

Because every shot is normalised to the 2048x1152 view, the boxes are
resolution-independent for on-map markers; the image written out is the
ORIGINAL screenshot, so the detector learns to find markers at any resolution.

Classes: 0 = mission (activity), 1 = district (area_loot).

Usage:  python sidecar/ai_engine/build_dataset.py   (writes sidecar/ai_engine/dataset/)
"""

import shutil
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

HERE = Path(__file__).resolve()
SIDECAR = HERE.parents[1]        # sidecar/
REPO = HERE.parents[2]           # repo root
sys.path.insert(0, str(SIDECAR))
from engine import ScanEngine  # noqa: E402
from engine.profiles import AREA_LOOT  # noqa: E402

SHOTS = REPO / "sample_screenshots"
OUT = HERE.parent / "dataset"
FOLDER_CITY = {"dc": "dc", "new_york": "ny", "brooklyn": "bk", "central_park": "cp"}
EXT = (".jpg", ".jpeg", ".png", ".webp")
VIEW_W, VIEW_H = 2048, 1152
MIN_SCORE = 0.30   # drop near-zero (mis-placed / empty) markers
BOX_SCALE = 1.25   # box side = unit * this, in view pixels
VAL_EVERY = 6      # ~1 in 6 shots to the val split


def collect():
    jobs, seen = [], set()
    for folder, city in FOLDER_CITY.items():
        d = SHOTS / folder
        if not d.exists():
            continue
        for p in sorted(d.rglob("*")):
            if p.is_file() and p.suffix.lower() in EXT and (city, p.stem) not in seen:
                seen.add((city, p.stem))
                jobs.append((p, city))
    return jobs


def main():
    if OUT.exists():
        shutil.rmtree(OUT)
    for sub in ("images/train", "images/val", "labels/train", "labels/val"):
        (OUT / sub).mkdir(parents=True, exist_ok=True)

    eng = ScanEngine()
    jobs = collect()
    n_box = 0
    verify = None
    for i, (path, city) in enumerate(jobs):
        try:
            r = eng.scan(city, path.read_bytes())
        except Exception:
            continue  # engine can't recognise it -> can't auto-label it
        prof = eng.profiles[r["map"]]
        mat = np.asarray(r["matrix"], float)  # view -> resized (2x3), usually identity
        W, H = Image.open(path).size
        lines, boxes = [], []
        for loc in prof.locations:
            v = r["results"].get(loc.marker)
            if not v or v["score"] < MIN_SCORE:
                continue
            rx = mat[0, 0] * loc.x + mat[0, 1] * loc.y + mat[0, 2]
            ry = mat[1, 0] * loc.x + mat[1, 1] * loc.y + mat[1, 2]
            cx, cy = rx / VIEW_W, ry / VIEW_H
            bw, bh = (loc.unit * BOX_SCALE) / VIEW_W, (loc.unit * BOX_SCALE) / VIEW_H
            cls = 1 if loc.role == AREA_LOOT else 0
            lines.append(f"{cls} {cx:.6f} {cy:.6f} {bw:.6f} {bh:.6f}")
            boxes.append((cx * W, cy * H, bw * W, bh * H, cls))
            n_box += 1
        if not lines:
            continue
        split = "val" if i % VAL_EVERY == 0 else "train"
        stem = f"{city}_{path.stem}"
        shutil.copy(path, OUT / "images" / split / f"{stem}{path.suffix}")
        (OUT / "labels" / split / f"{stem}.txt").write_text("\n".join(lines))
        if verify is None and r["map"] == "dc":
            verify = (path, boxes)

    (OUT / "data.yaml").write_text(
        "path: .\ntrain: images/train\nval: images/val\nnc: 2\n"
        "names: [mission, district]\n"
    )
    if verify:
        path, boxes = verify
        im = Image.open(path).convert("RGB")
        d = ImageDraw.Draw(im)
        for cx, cy, bw, bh, cls in boxes:
            col = (90, 200, 255) if cls == 0 else (120, 255, 140)
            d.rectangle([cx - bw / 2, cy - bh / 2, cx + bw / 2, cy + bh / 2], outline=col, width=3)
        im.save(OUT / "_verify_dc.jpg", quality=90)

    imgs = sum(1 for _ in (OUT / "images/train").glob("*")) + sum(1 for _ in (OUT / "images/val").glob("*"))
    print(f"dataset: {imgs} images, {n_box} marker boxes -> {OUT}")
    if verify:
        print(f"verify: {OUT / '_verify_dc.jpg'}  (boxes should sit on the markers)")


if __name__ == "__main__":
    main()
