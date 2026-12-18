"""The scan engine: detect the map, align, score every location, report.

This is the single entry point the sidecar talks to. It replaces the old
``MapScanner`` and removes the D.C. special-case: every map is scored through
the same loop over its :class:`~engine.profiles.MapProfile`.
"""

import hashlib
import time
from concurrent.futures import ThreadPoolExecutor

from PIL import Image

from .alignment import Aligner
from .catalog import Catalog
from .images import decode
from .profiles import MapProfile, load_all
from .scoring import decide, score_location


class ScanEngine:
    def __init__(self, max_detect_workers: int = 4):
        self.catalog = Catalog()
        self.profiles: dict[str, MapProfile] = load_all()
        self.aligners = {
            city: Aligner(profile.alignment) for city, profile in self.profiles.items()
        }
        self._pool = ThreadPoolExecutor(
            max_workers=max_detect_workers, thread_name_prefix="align"
        )

    def detect(self, image: Image.Image):
        """Find the one map that aligns. Raise if none or several match.

        Requiring a unique geometric match is what lets 'auto' reject
        off-zoom or cropped shots instead of guessing. Each map's alignment is
        independent, so we probe them in parallel; OpenCV releases the GIL
        during feature detection, so this genuinely overlaps the work. The
        outcome is identical to a sequential probe — every map is still tried
        and more than one match is still an error.
        """

        def attempt(aligner: Aligner):
            try:
                return aligner.align(image)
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

        if city == "auto":
            city, view, geo = self.detect(image)
        elif city in self.profiles:
            view, geo = self.aligners[city].align(image)
        else:
            raise ValueError("Unsupported map.")

        profile = self.profiles[city]
        results = {}
        for loc in profile.locations:
            top, masked = score_location(self.catalog, view, profile, loc)
            decision = decide(top, self.catalog.similar)
            results[loc.marker] = profile.build_row(loc, top, masked, decision)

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
