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
from pathlib import Path

from PIL import Image

from .alignment import Aligner
from .catalog import Catalog
from .images import decode
from .lock import LockFinder
from .profiles import MapProfile, load_all
from .scoring import score_location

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

        if self.localizer is not None:
            if city == "auto":
                city, view, geo = self.localizer.localize(image)
            elif city in self.profiles:
                city, view, geo = self.localizer.localize(image, force=city)
            else:
                raise ValueError("Unsupported map.")
        elif city == "auto":
            city, view, geo = self.detect(image)
        elif city in self.profiles:
            view, geo = self.aligners[city].align(image)
        else:
            raise ValueError("Unsupported map.")

        profile = self.profiles[city]
        results = {}
        for loc in profile.locations:
            results[loc.marker] = score_location(self.catalog, view, profile, loc, self.locks)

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
