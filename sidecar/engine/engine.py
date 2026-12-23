"""The scan engine: detect the map, align, score every location, report.

This is the single entry point the sidecar talks to. It replaces the old
``MapScanner`` and removes the D.C. special-case: every map is scored through
the same loop over its :class:`~engine.profiles.MapProfile`.
"""

import hashlib
import logging
import os
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path

import numpy as np
from PIL import Image, ImageOps

from .alignment import SIZE, Aligner
from .catalog import Catalog
from .images import decode, is_ultrawide
from .lock import LockFinder
from .profiles import AREA_LOOT, MapProfile, load_all
from .scoring import score_location
from .tilt import TiltLocator

log = logging.getLogger("div2-sidecar")


class ScanEngine:
    def __init__(self, max_detect_workers: int = 4):
        self.catalog = Catalog()
        self.locks = LockFinder()
        self.profiles: dict[str, MapProfile] = load_all()
        self.aligners = {
            city: Aligner(profile.alignment) for city, profile in self.profiles.items()
        }
        self._pool = ThreadPoolExecutor(
            max_workers=max_detect_workers, thread_name_prefix="align"
        )
        self.localizer = self._load_localizer()
        self.tilt = TiltLocator(
            self.aligners,
            self.profiles,
            self.localizer.detector if self.localizer is not None else None,
        )

    # Shipped detector, used when HYBRID_MODEL is unset.
    DEFAULT_MODEL = Path(__file__).resolve().parent.parent / "models" / "best.onnx"

    def _load_localizer(self):
        """Load the learned localiser (the hybrid detect+register path).

        Enabled by default: with ``HYBRID_MODEL`` unset we use the shipped model
        if it is present, because the hybrid recognises dim / off-resolution
        screenshots the SIFT aligner fails outright. ``HYBRID_MODEL`` overrides
        the path; setting it empty forces classic SIFT alignment. A load failure
        is logged and degrades to SIFT rather than taking the service down."""
        model = os.getenv("HYBRID_MODEL")
        if model is None:  # unset -> default-on when the shipped model exists
            model = str(self.DEFAULT_MODEL) if self.DEFAULT_MODEL.exists() else ""
        if not model:  # explicitly emptied, or no model on disk
            log.info("hybrid localiser off; using SIFT alignment")
            return None
        try:
            from .localize import HybridLocalizer

            loc = HybridLocalizer(model, self.profiles)
            log.info("hybrid localiser enabled: %s", model)
            return loc
        except Exception as exc:  # noqa: BLE001 - fall back to SIFT
            log.error("hybrid localiser disabled (%s: %s)", type(exc).__name__, exc)
            return None

    def detect(self, image: Image.Image):
        """Find the one map that aligns. Raise if none or several match.

        Prepare a zoom only once for maps with the same preprocessing.
        Submit all feature work before the matching jobs so even a single
        worker never blocks waiting for work behind it. Each map still tries
        its own scales in order and must win uniquely across all maps.
        """
        queries = {}
        for aligner in self.aligners.values():
            cfg = aligner.config
            levels = queries.setdefault((cfg.normalize_light, cfg.use_color_mask), {})
            for scale in cfg.scales:
                if scale not in levels:
                    levels[scale] = self._pool.submit(aligner.prepare, image, scale)

        def attempt(aligner: Aligner):
            cfg = aligner.config
            try:
                return aligner.align(image, queries[cfg.normalize_light, cfg.use_color_mask])
            except ValueError:
                return None

        outcomes = self._pool.map(attempt, self.aligners.values())
        matches = [
            (city, result)
            for city, result in zip(self.aligners, outcomes)
            if result is not None
        ]
        if len(matches) > 1:
            raise ValueError(
                "Multiple maps matched. Use a full screenshot at the reference zoom."
            )
        if not matches:
            raise ValueError(
                "Map not recognized. Use a full screenshot at the reference zoom."
            )
        city, (view, geo) = matches[0]
        return city, view, geo

    def scan(self, city: str, data: bytes) -> dict:
        """Scan ``data`` for ``city`` ('auto' to detect). Raise ValueError on bad input."""
        start = time.perf_counter()
        image = decode(data)

        if city != "auto" and city not in self.profiles:
            raise ValueError("Unsupported map.")

        if is_ultrawide(image):
            # Zoomed-in city maps stay flat at ultrawide; the full D.C. map is
            # drawn with a tilted camera. Take the flat path only when it puts
            # the map exactly at the reference position, else fit the tilt.
            flat = self._locate_flat_ultrawide(city, image)
            if flat is None:
                return self._scan_tilted(city, data, image, start)
            city, view, geo = flat
        elif self.localizer is not None:
            if city == "auto":
                city, view, geo = self.localizer.localize(image)
            else:
                city, view, geo = self.localizer.localize(image, force=city)
        elif city == "auto":
            city, view, geo = self.detect(image)
        else:
            view, geo = self.aligners[city].align(image)

        profile = self.profiles[city]
        results = {}
        for loc in profile.locations:
            results[loc.marker] = score_location(self.catalog, view, profile, loc, self.locks)
        return self._report(city, data, image, geo, results, start)

    # An ultrawide flat fit must sit at the reference zoom and position: the
    # hybrid localiser is lenient enough to "recognise" a tilted map at a
    # wrong scale, which would score nothing.
    FLAT_SCALE_TOLERANCE = 0.03
    FLAT_SHIFT_TOLERANCE = 24.0  # view px
    TILT_PAD = 96  # view px of black border around the upright tilted view

    def _near_reference(self, matrix, scale_to_view: float) -> bool:
        m = np.asarray(matrix, float)
        sx, sy = m[0, 0] / scale_to_view, m[1, 1] / scale_to_view
        return (
            abs(sx - 1) <= self.FLAT_SCALE_TOLERANCE
            and abs(sy - 1) <= self.FLAT_SCALE_TOLERANCE
            and np.abs(m[:, 2]).max() <= self.FLAT_SHIFT_TOLERANCE
        )

    def _locate_flat_ultrawide(self, city: str, image: Image.Image):
        """The 16:9 localisers on an ultrawide crop, accepted only at the
        reference geometry. Returns (city, view, geo) or None."""
        if self.localizer is not None:
            try:
                found = self.localizer.localize(image, force=None if city == "auto" else city)
                # The hybrid matrix maps screenshot pixels to the view.
                if self._near_reference(found[2]["matrix"], SIZE[0] / image.width):
                    return found
            except ValueError:
                pass
        try:
            if city == "auto":
                found = self.detect(image)
            else:
                found = (city, *self.aligners[city].align(image))
        except ValueError:
            return None
        # The SIFT matrix maps the resized view to the aligned view.
        return found if self._near_reference(found[2]["matrix"], 1.0) else None

    def _scan_tilted(self, city: str, data: bytes, image: Image.Image, start: float) -> dict:
        """Ultrawide: the map is drawn with a tilted camera (see ``engine.tilt``).

        Area loot icons are painted on the map plane, so they are read from the
        flattened view at their reference position. Activity markers stay
        upright, so they are read from the unwarped view at their projected
        position.
        """
        fit = self.tilt.locate(image, city)
        profile = self.profiles[fit.city]
        # Projected activities can sit at the frame edge, where their sampling
        # box would leave the image; a black border keeps them readable.
        pad = self.TILT_PAD
        upright = ImageOps.expand(fit.view, border=pad, fill=0)
        results = {}
        for loc in profile.locations:
            if loc.role == AREA_LOOT:
                view, at = fit.flat, loc
            else:
                x, y = fit.project(loc.x, loc.y)
                view, at = upright, replace(loc, x=x + pad, y=y + pad)
            results[loc.marker] = score_location(self.catalog, view, profile, at, self.locks)
        return self._report(fit.city, data, image, fit.geo(), results, start)

    @staticmethod
    def _report(city, data, image, geo, results, start) -> dict:
        if all(r["status"] == "unknown" for r in results.values()):
            raise ValueError(
                "No loot detected. Enable Target Loot and upload the full map."
            )

        return {
            "map": city,
            "imageHash": hashlib.sha256(data).hexdigest(),
            "results": results,
            "dimensions": list(image.size),
            "matrix": geo["matrix"],
            "elapsedMs": round((time.perf_counter() - start) * 1000),
        }
