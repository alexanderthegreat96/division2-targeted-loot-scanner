"""Learned localisation: an alternative to SIFT alignment.

A YOLO marker detector finds every loot/district marker, point-set registration
fits each map's known layout to those markers (identifying the map and the
transform), and that transform warps the screenshot into the canonical
2048x1152 view the scorer expects. Downstream scoring is untouched, so loot
identity stays a non-learned template match and new loot remains a file-drop.

The win over SIFT: registration fits the *constellation* of markers rather than
trusting fixed pixels, so it survives dim and off-resolution screenshots that
SIFT alignment fails outright. This module is the single source of truth for the
detector + registration; the ``ml/`` research scripts re-export from here.

Everything in registration is normalised to [0,1]: a marker's fractional screen
position equals its fractional position in the reference view, so the fit is
near-identity for on-map markers and ICP converges in a couple of iterations.

Enabled only when ``HYBRID_MODEL`` points at an ONNX detector; otherwise the
engine uses SIFT exactly as before. ``onnxruntime`` is imported lazily so it
stays an optional dependency.
"""

from __future__ import annotations

from pathlib import Path

import cv2 as cv
import numpy as np
from PIL import Image

from .profiles import AREA_LOOT

VIEW_W, VIEW_H = 2048, 1152
MATCH_RADIUS = 0.035   # normalised distance that counts as a match
MAX_ITERS = 12


# --------------------------------------------------------------------------
# detector (the one learned component)
# --------------------------------------------------------------------------
class Detector:
    """ONNX marker detector (CPU). Returns detections in original pixels."""

    def __init__(self, onnx_path, imgsz=1280, conf=0.25, iou=0.45):
        import onnxruntime as ort  # lazy: optional dependency

        self.sess = ort.InferenceSession(str(onnx_path), providers=["CPUExecutionProvider"])
        self.input = self.sess.get_inputs()[0].name
        self.imgsz, self.conf, self.iou = imgsz, conf, iou

    def _letterbox(self, img: np.ndarray):
        h, w = img.shape[:2]
        s = self.imgsz / max(h, w)
        nw, nh = round(w * s), round(h * s)
        canvas = np.full((self.imgsz, self.imgsz, 3), 114, np.uint8)
        px, py = (self.imgsz - nw) // 2, (self.imgsz - nh) // 2
        canvas[py:py + nh, px:px + nw] = cv.resize(img, (nw, nh), interpolation=cv.INTER_LINEAR)
        return canvas, s, px, py

    def detect(self, image):
        """image: PIL.Image, path, or HxWx3 RGB array.
        Returns (detections, (W, H)); each detection is (cx, cy, w, h, cls, conf)
        in original image pixels."""
        if isinstance(image, (str, Path)):
            image = np.asarray(Image.open(image).convert("RGB"))
        elif isinstance(image, Image.Image):
            image = np.asarray(image.convert("RGB"))
        H, W = image.shape[:2]
        canvas, s, px, py = self._letterbox(image)
        x = canvas.astype(np.float32).transpose(2, 0, 1)[None] / 255.0
        out = self.sess.run(None, {self.input: x})[0][0].T  # (anchors, 6)
        boxes, scores = out[:, :4], out[:, 4:]
        cls = scores.argmax(1)
        conf = scores.max(1)
        keep = conf >= self.conf
        boxes, cls, conf = boxes[keep], cls[keep], conf[keep]
        if len(boxes) == 0:
            return [], (W, H)
        # cxcywh (letterbox space) -> xywh for NMS
        rects = [[float(b[0] - b[2] / 2), float(b[1] - b[3] / 2), float(b[2]), float(b[3])] for b in boxes]
        idx = cv.dnn.NMSBoxes(rects, conf.tolist(), self.conf, self.iou)
        dets = []
        for i in np.array(idx).ravel():
            b = boxes[i]
            cx = (b[0] - px) / s
            cy = (b[1] - py) / s
            dets.append((float(cx), float(cy), float(b[2] / s), float(b[3] / s), int(cls[i]), float(conf[i])))
        return dets, (W, H)


# --------------------------------------------------------------------------
# point-set registration: detected markers -> map layout + transform
# --------------------------------------------------------------------------
def reference(prof) -> list[tuple]:
    """(nx, ny, cls, marker, name) per location, normalised to the view."""
    out = []
    for loc in prof.locations:
        cls = 1 if loc.role == AREA_LOOT else 0
        out.append((loc.x / VIEW_W, loc.y / VIEW_H, cls, loc.marker, loc.name))
    return out


def _fit(src: np.ndarray, dst: np.ndarray):
    """Least-squares uniform scale + translation mapping src -> dst (no rotation,
    the map is north-up)."""
    if len(src) < 2:
        return 1.0, np.zeros(2)
    sm, dm = src.mean(0), dst.mean(0)
    sc, dc = src - sm, dst - dm
    s = float((sc * dc).sum() / max((sc * sc).sum(), 1e-9))
    return s, dm - s * sm


def _icp(det: np.ndarray, ref: list[tuple]):
    """ICP with class-aware greedy nearest matching. Returns (inliers,
    {det_idx: ref_idx}, (s, t))."""
    dxy, dcls = det[:, :2], det[:, 2].astype(int)
    rxy = np.array([[r[0], r[1]] for r in ref])
    rcls = np.array([r[2] for r in ref])
    s, t, assign = 1.0, np.zeros(2), {}
    for _ in range(MAX_ITERS):
        proj = s * dxy + t
        cand = []
        for j in range(len(proj)):
            d2 = ((rxy - proj[j]) ** 2).sum(1)
            d2 = np.where(rcls == dcls[j], d2, np.inf)
            i = int(np.argmin(d2))
            if d2[i] < MATCH_RADIUS ** 2:
                cand.append((d2[i], j, i))
        cand.sort()
        new, used = {}, set()
        for _, j, i in cand:
            if i not in used and j not in new:
                new[j] = i
                used.add(i)
        if not new:
            break
        src = dxy[list(new)]
        dst = rxy[[new[j] for j in new]]
        s, t = _fit(src, dst)
        if new == assign:
            break
        assign = new
    return len(assign), assign, (s, t)


def register(detections, profiles):
    """detections: iterable of (x, y, cls) normalised to [0,1].
    Returns (map_id, inliers, {det_idx: (marker, name)}, (scale, translation))."""
    det = np.asarray(list(detections), float)
    best = None
    for map_id, prof in profiles.items():
        ref = reference(prof)
        inliers, assign, tr = _icp(det, ref)
        named = {j: (ref[i][3], ref[i][4]) for j, i in assign.items()}
        if best is None or inliers > best[1]:
            best = (map_id, inliers, named, tr)
    return best


# --------------------------------------------------------------------------
# localizer: detect -> register -> warp to the canonical view
# --------------------------------------------------------------------------
class HybridLocalizer:
    """Detector + registration as a drop-in replacement for SIFT alignment.

    ``localize(image)`` returns ``(map_id, view, geo)`` just like the SIFT
    aligner: ``view`` is the canonical 2048x1152 RGB image and ``geo`` carries
    the 2x3 affine plus inlier counts.
    """

    MIN_INLIERS = 6  # enough markers matched to trust the transform

    def __init__(self, onnx_path, profiles, **detector_kw):
        self.detector = Detector(onnx_path, **detector_kw)
        self.profiles = profiles

    def localize(self, image: Image.Image, force: str | None = None):
        dets, (W, H) = self.detector.detect(image)
        norm = [(cx / W, cy / H, cls) for cx, cy, w, h, cls, conf in dets]
        if not norm:
            raise ValueError("No markers detected.")
        map_id, inliers, _named, (s, t) = register(norm, self.profiles)
        if force is not None and force in self.profiles:
            # re-fit against the forced map only
            ref = reference(self.profiles[force])
            inliers, _assign, (s, t) = _icp(np.asarray(norm, float), ref)
            map_id = force
        if inliers < self.MIN_INLIERS:
            raise ValueError(f"Registration failed ({inliers} inliers).")

        matrix = np.array(
            [[VIEW_W * s / W, 0.0, VIEW_W * float(t[0])],
             [0.0, VIEW_H * s / H, VIEW_H * float(t[1])]], np.float32
        )
        arr = np.asarray(image.convert("RGB"))
        view = Image.fromarray(cv.warpAffine(arr, matrix, (VIEW_W, VIEW_H), flags=cv.INTER_CUBIC))
        geo = dict(matrix=matrix.round(6).tolist(), inliers=int(inliers), matches=len(dets))
        return map_id, view, geo
