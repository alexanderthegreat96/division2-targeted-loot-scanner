"""Fit a north-up similarity transform and warp the original RGB screenshot.

City landmarks span multiple in-game lighting conditions. Only geometry sees
the locally normalized greyscale image. D.C. keeps its original calibration.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from pathlib import Path

import cv2 as cv
import numpy as np
from PIL import Image

cv.setNumThreads(1)
SIZE = (2048, 1152)


def detect_features(gray: np.ndarray, mask=None):
    """SIFT keypoints + descriptors, computed at half resolution for speed.

    Point coordinates are scaled back up to the full 2048x1152 frame.
    """
    points, descriptors = cv.SIFT_create(nfeatures=4800).detectAndCompute(
        cv.resize(gray, (1024, 576), interpolation=cv.INTER_AREA), mask
    )
    return np.float32([p.pt for p in points]) * 2, descriptors


def color_mask(view_rgb: Image.Image) -> np.ndarray:
    """A 1024x576 SIFT mask: the lit map area, minus the green loot icons.

    Works at any zoom — the map boundary and icons are found from pixel colour
    rather than fixed coordinates. The map area is the lit (non-black) region;
    icons are the strongly-green pixels, which we dilate and subtract so loot
    markers never contribute geometry.
    """
    small = cv.resize(np.asarray(view_rgb), (1024, 576), interpolation=cv.INTER_AREA)
    r = small[:, :, 0].astype(np.float32)
    g = small[:, :, 1].astype(np.float32)
    b = small[:, :, 2].astype(np.float32)

    lit = ((r + g + b) / 3 > 35).astype(np.uint8) * 255
    lit = cv.morphologyEx(
        lit, cv.MORPH_CLOSE, cv.getStructuringElement(cv.MORPH_ELLIPSE, (21, 21))
    )
    n, labels, stats, _ = cv.connectedComponentsWithStats(lit)
    map_area = np.zeros_like(lit)
    for i in range(1, n):
        if stats[i, cv.CC_STAT_AREA] >= 1024 * 576 * 0.03:
            map_area[labels == i] = 255

    icon = ((g > 80) & (g > 2.0 * r + 10) & (g > 1.4 * b + 10)).astype(np.uint8)
    icon = cv.dilate(icon, cv.getStructuringElement(cv.MORPH_ELLIPSE, (25, 25)))
    return np.where(icon > 0, np.uint8(0), map_area)


def local_contrast(gray: Image.Image) -> Image.Image:
    """Normalize against local brightness and contrast, as in the city references."""
    pixels = np.asarray(gray, np.float32)
    mean = cv.GaussianBlur(pixels, (0, 0), 12)
    spread = np.sqrt(cv.GaussianBlur((pixels - mean) ** 2, (0, 0), 12)) + 4
    return Image.fromarray(np.clip((pixels - mean) / spread * 48 + 128, 0, 255).astype(np.uint8))


@dataclass
class AlignmentConfig:
    """Per-map alignment thresholds and query preprocessing."""

    ref_npz: Path
    min_span: tuple[int, int] = (600, 260)
    ratio: float = 0.74  # Lowe ratio test
    max_scale_dev: float = 0.06
    min_matches: int = 12
    scales: tuple[float, ...] = (1.0,)  # zoom levels to retry
    use_color_mask: bool = False
    normalize_light: bool = False
    # When the plain pass fails, retry the query with local_contrast. Lets very
    # dim ("dark mode") D.C. shots align without disturbing the normal path.
    light_fallback: bool = False
    failure_message: str = "Map not recognized. Use a full screenshot at the reference zoom."


class Aligner:
    def __init__(self, config: AlignmentConfig):
        self.config = config
        with np.load(config.ref_npz, allow_pickle=False) as data:
            self.points = data["points"]
            self.desc = data["desc"].astype("f")
        self.min_span = config.min_span
        if config.normalize_light:
            # Compact city maps cannot always cover the D.C. span.
            self.min_span = np.minimum(config.min_span, 0.6 * np.ptp(self.points, axis=0))
        # A contrast-normalizing rescue aligner over the same reference, used
        # only when the plain pass can't align (very dim shots).
        self._fallback = None
        if config.light_fallback and not config.normalize_light:
            self._fallback = Aligner(
                replace(config, normalize_light=True, light_fallback=False)
            )

    def align(self, image: Image.Image, prepared=None):
        """Align ``image``, retrying at each configured zoom. Returns (view, geo)."""
        last_err = ValueError(self.config.failure_message)
        for scale in self.config.scales:
            try:
                query = self.prepare(image, scale) if prepared is None else prepared[scale].result()
                return self._match(*query)
            except ValueError as exc:
                last_err = exc
        if self._fallback is not None:
            try:
                return self._fallback.align(image)
            except ValueError as exc:
                last_err = exc
        raise last_err

    # -- scaling -----------------------------------------------------------

    @staticmethod
    def _zoom(image: Image.Image, scale: float) -> Image.Image:
        """Pad (scale>1, map appears smaller) or centre-crop (scale<1)."""
        if scale == 1.0:
            return image
        w, h = image.size
        if scale > 1.0:
            nw, nh = int(w * scale + 0.5), int(h * scale + 0.5)
            canvas = Image.new("RGB", (nw, nh), 0)
            canvas.paste(image, ((nw - w) // 2, (nh - h) // 2))
            return canvas
        cw, ch = max(1, int(w * scale + 0.5)), max(1, int(h * scale + 0.5))
        x0, y0 = (w - cw) // 2, (h - ch) // 2
        return image.crop((x0, y0, x0 + cw, y0 + ch))

    def prepare(self, image: Image.Image, scale: float):
        """Build a reusable RGB view and its geometry features at one zoom."""
        cfg = self.config
        view = self._zoom(image, scale).resize(SIZE, Image.Resampling.LANCZOS)
        query_mask = color_mask(view) if cfg.use_color_mask else None
        gray = view.convert("L")
        if cfg.normalize_light:
            gray = local_contrast(gray)
        points, desc = detect_features(np.asarray(gray), query_mask)
        return view, points, desc

    def _match(self, view, points, desc):
        cfg = self.config
        error = ValueError(cfg.failure_message)
        if desc is None or len(desc) < 2:
            raise error
        matches = [
            m
            for m, n in cv.BFMatcher().knnMatch(self.desc, desc, k=2)
            if m.distance < cfg.ratio * n.distance
        ]
        if len(matches) < cfg.min_matches:
            raise error
        src = self.points[[m.queryIdx for m in matches]]
        dst = points[[m.trainIdx for m in matches]]
        mat, ok = cv.estimateAffinePartial2D(src, dst, ransacReprojThreshold=3)
        if mat is None:
            raise error
        ok_mask = ok.ravel() > 0
        inliers = src[ok_mask]
        dst_inliers = dst[ok_mask]
        if (
            len(inliers) < 12
            or len(inliers) < 0.35 * len(matches)
            or np.any(np.ptp(inliers, axis=0) < self.min_span)
            or np.any(np.ptp(dst_inliers, axis=0) < self.min_span)
        ):
            raise error
        scale = mat[0, 0]
        shift = mat[:, 2]
        lo, hi = 1 - cfg.max_scale_dev, 1 + cfg.max_scale_dev
        if abs(mat[1, 0]) > 0.005 or not lo <= scale <= hi or max(abs(shift)) > 120:
            raise error
        # The map is north-up. Refine axis-aligned scale and translation with
        # median displacements so tiny SIFT rotations cannot shift edge icons.
        delta = dst[ok_mask] - inliers
        if abs(scale - 1) < 0.002:
            scale = 1.0
        shift = np.median(delta - (scale - 1) * inliers, axis=0)
        mat = np.array([[scale, 0, shift[0]], [0, scale, shift[1]]])
        if scale == 1.0 and max(abs(shift - np.round(shift))) < 0.25:
            mat[:, 2] = np.round(shift)
        if scale == 1.0 and max(abs(shift)) < 0.5:
            mat = np.eye(2, 3)
        else:
            view = Image.fromarray(
                cv.warpAffine(
                    np.asarray(view), mat, SIZE,
                    flags=cv.INTER_CUBIC | cv.WARP_INVERSE_MAP,
                )
            )
        return view, dict(
            matrix=mat.round(6).tolist(), inliers=len(inliers), matches=len(matches)
        )
