"""Ultrawide support: locate a map drawn with the tilted ultrawide camera.

At 21:9 and wider the game keeps the 16:9 HUD. The zoomed-in city maps stay
flat (the engine scans them like 16:9), but the full D.C. map is rendered
with a tilted 3D camera, so the flat scale + shift fit cannot line it up. After ``images.decode`` has centre-cropped the shot to 16:9 we instead fit
a homography ``H`` from the reference view (2048x1152) to the screenshot view:

1. Seed ``H`` from SIFT landmarks, and from a calibrated prior for the map.
2. Refine each seed against the loot markers the ONNX detector finds
   (class-aware nearest marker, then a RANSAC homography refit).
3. Reject fits whose shape is far from the calibrated tilt.

Scoring then reads each location the way the game draws it:

* area loot icons are painted onto the map plane and tilt with it, so they
  are read from a *flattened* view (the screenshot warped back by ``H``);
* activity markers are upright billboards that do not tilt, so they are read
  from the unwarped screenshot at their projected position.

Only maps with a calibrated tilt (``TILT``) are supported.
"""

from __future__ import annotations

from dataclasses import dataclass

import cv2 as cv
import numpy as np
from PIL import Image

from .alignment import SIZE, Aligner, detect_features
from .profiles import AREA_LOOT, MapProfile

SIFT_RATIO = 0.8
SIFT_MIN_INLIERS = 15
SNAP_RADIUS = 40.0  # view px between a projected location and a detected marker
REFIT_THRESHOLD = 6.0  # RANSAC reprojection threshold, view px
REFINE_ITERS = 4
SHIFT_RANGE = 160.0  # max seed offset searched, view px
SHIFT_TOLERANCE = 12.0  # offsets this close vote together
ZOOM_STEP = 0.025
POLISH_RADIUS = 15.0  # a marker this close to its projected location counts
FULL_FIT_MIN = 10  # pairs needed before freeing the full homography


@dataclass(frozen=True)
class TiltProfile:
    """Calibrated ultrawide camera for one map (see ``shape``)."""

    prior: tuple  # 3x3 homography, reference view -> screenshot view
    squash: tuple[float, float]  # accepted vertical squash range
    taper: tuple[float, float]  # accepted top/bottom width ratio range (the tilt)
    zoom: tuple[float, float]  # screen zoom searched around the prior
    min_markers: int  # markers within POLISH_RADIUS needed to trust a fit
    # Share of detected markers the fit must explain. Guards maps where only a
    # few loot icons show: a loose fit cannot ignore most of what is on screen.
    min_explained: float = 0.0


# D.C.: calibrated from two native 3440x1440 screenshots (fitted shapes:
# squash 0.96 / 1.05, taper 0.595 / 0.582); the prior is their mean. The
# windowed 3415x1347 capture at a different zoom is rejected, as it should be.
DC_PRIOR = (
    (0.91018365, -0.37735437, 28.81474567),
    (0.00141236, 0.56074835, 89.8043963),
    (1.46e-06, -0.00035761, 1.0),
)
# The tilt is the camera the game uses while a location is selected (hovered),
# and it is the same for every map, so the cities reuse the D.C. tilt (taper)
# and only search their own zoom; squash scales with zoom, taper does not.
# Observed hovered city zooms: Brooklyn 0.735 / 0.771, New York 0.843. With
# nine locations a city may show only two or three loot icons, so cities
# accept two markers but must explain most of what the detector found.
# Widen ranges only with screenshots to back it.
CITY_TILT = TiltProfile(DC_PRIOR, squash=(0.55, 1.20), taper=(0.52, 0.66),
                        zoom=(0.65, 1.10), min_markers=2, min_explained=0.6)
TILT: dict[str, TiltProfile] = {
    "dc": TiltProfile(DC_PRIOR, squash=(0.85, 1.20), taper=(0.52, 0.66),
                      zoom=(0.95, 1.05), min_markers=12),
    "ny": CITY_TILT,
    "bk": CITY_TILT,
    "cp": CITY_TILT,
}


@dataclass
class TiltFit:
    city: str
    H: np.ndarray  # reference view -> ``view``
    view: Image.Image  # the screenshot, resized to the canonical size
    flat: Image.Image  # the screenshot warped back onto the reference view
    markers: int
    sift: int

    def project(self, x: float, y: float) -> tuple[float, float]:
        p = self.H @ (x, y, 1.0)
        return float(p[0] / p[2]), float(p[1] / p[2])

    def geo(self) -> dict:
        return dict(
            matrix=(self.H / self.H[2, 2]).round(8).tolist(),
            projection="perspective",
            inliers=self.markers,
            matches=self.sift,
        )


def shape(H: np.ndarray) -> tuple[float, float]:
    """(vertical squash, top/bottom width ratio) of the reference frame under H."""
    w, h = SIZE
    tl, tr, br, bl = cv.perspectiveTransform(
        np.float32([[0, 0], [w, 0], [w, h], [0, h]])[None], H
    )[0]
    squash = ((bl[1] + br[1]) - (tl[1] + tr[1])) / 2 / h
    taper = (tr[0] - tl[0]) / max(br[0] - bl[0], 1e-6)
    return float(squash), float(taper)


def _sane(H: np.ndarray | None, tilt: TiltProfile) -> bool:
    if H is None or not np.all(np.isfinite(H)) or abs(H[2, 2]) < 1e-9:
        return False
    squash, taper = shape(H)
    return (
        tilt.squash[0] <= squash <= tilt.squash[1]
        and tilt.taper[0] <= taper <= tilt.taper[1]
    )


class TiltLocator:
    def __init__(self, aligners: dict[str, Aligner], profiles: dict[str, MapProfile], detector=None):
        self.aligners = aligners
        self.profiles = profiles
        self.detector = detector

    def locate(self, image: Image.Image, city: str = "auto") -> TiltFit:
        """Fit the tilted map in a 16:9 ``image``; raise ValueError on failure."""
        if city == "auto":
            cities = list(TILT)
        elif city in TILT:
            cities = [city]
        elif city in self.profiles:
            # Cities are scanned flat (the zoomed-in city view); getting here
            # means that failed, typically the overview map was captured.
            raise ValueError(
                f"Could not align {self.profiles[city].name}. Open the "
                "zoomed-in city map at the default zoom and capture it whole."
            )
        else:
            raise ValueError("Unsupported map.")

        view = image.resize(SIZE, Image.Resampling.LANCZOS)
        points, desc = detect_features(np.asarray(view.convert("L")))
        markers = self._markers(view)
        fits = [f for c in cities if (f := self._fit_city(c, view, points, desc, markers))]
        if not fits:
            raise ValueError(
                "Map not recognized. Use the full map at the default zoom, "
                "ideally with the cursor off the map icons so nothing is selected."
            )
        fits.sort(key=lambda f: f.markers, reverse=True)
        if len(fits) > 1 and fits[0].markers == fits[1].markers:
            raise ValueError(
                "Multiple maps matched. Choose the map, or move the cursor off "
                "the map icons so nothing is selected."
            )
        best = fits[0]
        best.flat = Image.fromarray(
            cv.warpPerspective(
                np.asarray(view), best.H, SIZE, flags=cv.INTER_CUBIC | cv.WARP_INVERSE_MAP
            )
        )
        return best

    # -- internals -------------------------------------------------------

    def _markers(self, view: Image.Image):
        if self.detector is None:
            return None
        dets, _ = self.detector.detect(view)
        if not dets:
            return None
        return (
            np.float32([[d[0], d[1]] for d in dets]),
            np.array([d[4] for d in dets]),
        )

    def _fit_city(self, city, view, points, desc, markers) -> TiltFit | None:
        tilt = TILT[city]
        aligner = self.aligners[city]
        seeds = [np.array(tilt.prior, np.float64)]
        sift_inliers = 0
        if desc is not None and len(desc) >= 2:
            matches = [
                m for m, n in cv.BFMatcher().knnMatch(aligner.desc, desc.astype("f"), k=2)
                if m.distance < SIFT_RATIO * n.distance
            ]
            if len(matches) >= SIFT_MIN_INLIERS:
                src = aligner.points[[m.queryIdx for m in matches]]
                dst = points[[m.trainIdx for m in matches]]
                H, ok = cv.findHomography(src, dst, cv.RANSAC, 4.0)
                if H is not None:
                    sift_inliers = int(ok.sum())
                    if sift_inliers >= SIFT_MIN_INLIERS and _sane(H, tilt):
                        seeds.insert(0, H)

        locs = self.profiles[city].locations
        ref = np.float32([[l.x, l.y] for l in locs])
        ref_cls = np.array([1 if l.role == AREA_LOOT else 0 for l in locs])

        if markers is None:
            # No detector: only a SIFT seed with solid support is usable.
            if len(seeds) > 1 and sift_inliers >= 2 * SIFT_MIN_INLIERS:
                return TiltFit(city, seeds[0], view, view, 0, sift_inliers)
            return None
        fits = []
        for H in seeds:
            count, H = self._refine(H, ref, ref_cls, markers, tilt)
            if count:
                residual = self._pairs(H, ref, ref_cls, markers, POLISH_RADIUS)[1]
                fits.append((count, residual / count, H))
        if not fits:
            return None
        # Seeds within 10% of the best marker count compete on mean error: one
        # extra loosely-snapped marker should not beat a tighter fit.
        top = max(f[0] for f in fits)
        count, _err, H = min((f for f in fits if f[0] >= 0.9 * top), key=lambda f: f[1])
        if count < tilt.min_markers or count < tilt.min_explained * len(markers[0]):
            return None
        return TiltFit(city, H, view, view, count, sift_inliers)

    @staticmethod
    def _shift(H, ref, ref_cls, markers):
        """Translate ``H`` by the offset that lines up the most markers.

        The map's on-screen position varies a little between screenshots, so
        a seed (the calibrated prior in particular) can be tens of pixels off.
        """
        det_xy, det_cls = markers
        proj = cv.perspectiveTransform(ref[None], H)[0]
        # Pairwise offsets between same-class (location, marker) pairs.
        offsets = (det_xy[None] - proj[:, None])[ref_cls[:, None] == det_cls[None]]
        offsets = offsets[np.abs(offsets).max(1) <= SHIFT_RANGE]
        if not len(offsets):
            return H
        # Vote: the offset with the most others within SHIFT_TOLERANCE wins.
        close = np.linalg.norm(offsets[:, None] - offsets[None], axis=2) < SHIFT_TOLERANCE
        votes = close.sum(1)
        best = offsets[close[np.argmax(votes)]].mean(0)
        T = np.array([[1, 0, best[0]], [0, 1, best[1]], [0, 0, 1]], np.float64)
        return T @ H

    @staticmethod
    def _pairs(H, ref, ref_cls, markers, radius):
        """Greedy class-aware (location, marker) pairs within ``radius``."""
        det_xy, det_cls = markers
        proj = cv.perspectiveTransform(ref[None], H)[0]
        cand = []
        for i, p in enumerate(proj):
            d = np.linalg.norm(det_xy - p, axis=1)
            d[det_cls != ref_cls[i]] = np.inf
            for j in np.flatnonzero(d < radius):
                cand.append((d[j], i, int(j)))
        pairs, used_i, used_j, total = [], set(), set(), 0.0
        for dist, i, j in sorted(cand):
            if i not in used_i and j not in used_j:
                pairs.append((i, j))
                used_i.add(i)
                used_j.add(j)
                total += dist
        return pairs, total

    @classmethod
    def _zoom_shift(cls, H, ref, ref_cls, markers, tilt):
        """Stage 1: keep the calibrated tilt, fit a screen zoom + shift.

        All maps share the ultrawide camera; they differ in zoom and position.
        Three parameters need only a handful of markers, which matters for the
        nine-location city maps.
        """
        det_xy = markers[0]
        cx, cy = SIZE[0] / 2, SIZE[1] / 2
        best = None
        for s in np.arange(tilt.zoom[0], tilt.zoom[1] + 1e-9, ZOOM_STEP):
            Z = np.array([[s, 0, cx * (1 - s)], [0, s, cy * (1 - s)], [0, 0, 1]])
            Hs = cls._shift(Z @ H, ref, ref_cls, markers)
            pairs, dist = cls._pairs(Hs, ref, ref_cls, markers, SNAP_RADIUS)
            key = (len(pairs), -dist)
            if best is None or key > best[0]:
                best = (key, Hs)
        H = best[1]
        # Least-squares polish of zoom + shift on the snapped pairs.
        for radius in (SNAP_RADIUS, SNAP_RADIUS / 2, POLISH_RADIUS):
            pairs, _ = cls._pairs(H, ref, ref_cls, markers, radius)
            if len(pairs) < 2:
                break
            src = cv.perspectiveTransform(ref[[i for i, _ in pairs]][None], H)[0]
            dst = det_xy[[j for _, j in pairs]]
            sm, dm = src.mean(0), dst.mean(0)
            s = float(((src - sm) * (dst - dm)).sum() / max(((src - sm) ** 2).sum(), 1e-9))
            if not 0.8 <= s <= 1.25:  # a polish step, not a new zoom search
                break
            t = dm - s * sm
            H = np.array([[s, 0, t[0]], [0, s, t[1]], [0, 0, 1]]) @ H
        pairs, _ = cls._pairs(H, ref, ref_cls, markers, POLISH_RADIUS)
        return len(pairs), H

    @classmethod
    def _refine(cls, H, ref, ref_cls, markers, tilt):
        det_xy = markers[0]
        count, H = cls._zoom_shift(H, ref, ref_cls, markers, tilt)
        if not _sane(H, tilt):
            return 0, H
        # Stage 2: with plenty of markers, free the full homography so small
        # per-shot differences in the tilt are absorbed too.
        for _ in range(REFINE_ITERS):
            pairs, _ = cls._pairs(H, ref, ref_cls, markers, SNAP_RADIUS)
            if len(pairs) < FULL_FIT_MIN:
                break
            src = ref[[i for i, _ in pairs]]
            dst = det_xy[[j for _, j in pairs]]
            H2, _ok = cv.findHomography(src, dst, cv.RANSAC, REFIT_THRESHOLD)
            if not _sane(H2, tilt):
                break
            new_count = len(cls._pairs(H2, ref, ref_cls, markers, POLISH_RADIUS)[0])
            if new_count < count:
                break
            converged = np.allclose(H2 / H2[2, 2], H / H[2, 2], atol=1e-4)
            H, count = H2, new_count
            if converged:
                break
        return count, H
