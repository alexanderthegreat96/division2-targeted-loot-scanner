"""From sidecar, run python -m unittest discover -s tests."""

import io
import os
import unittest
from unittest.mock import patch

import numpy as np
from PIL import Image

from engine import ScanEngine
from engine.alignment import SIZE, local_contrast
from engine.catalog import SIZES
from engine import tilt
from engine.images import decode, is_ultrawide
from engine.lock import load_lock, lock_flags
from engine.profiles import ACTIVITY, AREA_LOOT, Location
from engine.scoring import decide, score_location


def png(width, height, fill=(0, 0, 0)):
    buf = io.BytesIO()
    Image.new("RGB", (width, height), fill).save(buf, "PNG")
    return buf.getvalue()


class DecodeTest(unittest.TestCase):
    def test_16_9_passes_through(self):
        self.assertEqual(decode(png(2560, 1440)).size, (2560, 1440))

    def test_ultrawide_centre_cropped(self):
        for size, expected in [
            ((3440, 1440), (2560, 1440)),  # 21:9
            ((2560, 1080), (1920, 1080)),  # 21:9
            ((5120, 1440), (2560, 1440)),  # 32:9
            ((3415, 1347), (2395, 1347)),  # windowed ultrawide capture
        ]:
            with self.subTest(size=size):
                self.assertEqual(decode(png(*size)).size, expected)

    def test_crop_keeps_the_centre(self):
        img = Image.new("RGB", (3440, 1440), (255, 0, 0))
        img.paste((0, 255, 0), (440, 0, 3000, 1440))  # the centre 16:9 band
        buf = io.BytesIO()
        img.save(buf, "PNG")
        out = decode(buf.getvalue())
        self.assertEqual(out.getpixel((0, 0)), (0, 255, 0))
        self.assertEqual(out.getpixel((out.width - 1, 0)), (0, 255, 0))

    def test_rejected_shapes(self):
        for size, message in [
            ((1920, 1200), "16:9 or ultrawide"),  # 16:10 is not supported yet
            ((1440, 1440), "16:9 or ultrawide"),
            ((5000, 1300), "16:9 or ultrawide"),  # wider than 32:9
            ((6000, 1500), "too large"),  # over 5120 px per side
            ((1024, 576), "too small"),
            ((2400, 700), "too small"),  # ultrawide that crops to 1244 x 700
        ]:
            with self.subTest(size=size), self.assertRaisesRegex(ValueError, message):
                decode(png(*size))

    def test_ultrawide_flag(self):
        self.assertFalse(is_ultrawide(decode(png(2560, 1440))))
        self.assertTrue(is_ultrawide(decode(png(3440, 1440))))
        self.assertTrue(is_ultrawide(decode(png(5120, 1440))))


class FakeDetector:
    """Returns given markers as detector output: (cx, cy, w, h, cls, conf)."""

    def __init__(self, markers):
        self.markers = markers

    def detect(self, image):
        return [(x, y, 30.0, 30.0, c, 0.9) for x, y, c in self.markers], image.size


class TiltTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.engine = ScanEngine()
        cls.addClassCleanup(cls.engine._pool.shutdown)
        cls.prior = np.array(tilt.TILT["dc"].prior)

    def markers(self, H):
        """One detector marker per D.C. location, projected through ``H``."""
        out = []
        for loc in self.engine.profiles["dc"].locations:
            p = H @ (loc.x, loc.y, 1.0)
            out.append((p[0] / p[2], p[1] / p[2], 1 if loc.role == AREA_LOOT else 0))
        return out

    def test_calibration_is_tilted(self):
        prior = tilt.TILT["dc"]
        self.assertTrue(tilt._sane(self.prior, prior))
        # A flat (16:9) map, at any zoom, must never pass as tilted.
        for scale in (0.8, 1.0, 1.2):
            flat = np.diag([scale, scale, 1.0])
            self.assertFalse(tilt._sane(flat, prior))

    def test_recovers_offset_tilt_from_markers(self):
        # The map is 45 px right / 30 px down of the calibrated prior; with
        # no SIFT support the prior seed + marker shift search must find it.
        shift = np.array([[1, 0, 45], [0, 1, -30], [0, 0, 1]], float)
        truth = shift @ self.prior
        locator = tilt.TiltLocator(
            self.engine.aligners, self.engine.profiles, FakeDetector(self.markers(truth))
        )
        fit = locator.locate(Image.new("RGB", (2560, 1440)), "dc")
        self.assertEqual(fit.city, "dc")
        self.assertEqual(fit.markers, len(self.engine.profiles["dc"].locations))
        for loc in self.engine.profiles["dc"].locations:
            p = truth @ (loc.x, loc.y, 1.0)
            np.testing.assert_allclose(fit.project(loc.x, loc.y), p[:2] / p[2], atol=0.5)
        self.assertEqual(fit.geo()["projection"], "perspective")

    def test_too_few_markers_rejected(self):
        few = self.markers(self.prior)[: tilt.TILT["dc"].min_markers - 1]
        locator = tilt.TiltLocator(self.engine.aligners, self.engine.profiles, FakeDetector(few))
        with self.assertRaisesRegex(ValueError, "Map not recognized"):
            locator.locate(Image.new("RGB", (2560, 1440)), "dc")

    def test_untilted_map_gets_city_view_hint(self):
        # Cities are scanned flat; reaching the tilt path means the overview
        # map was captured instead of the zoomed-in city map.
        with self.assertRaisesRegex(ValueError, "zoomed-in city map"):
            self.engine.tilt.locate(Image.new("RGB", (2560, 1440)), "ny")

    def test_ultrawide_scan_reads_each_icon_type_correctly(self):
        # Area loot is painted on the map: read from the flattened view at its
        # reference spot. Activities are upright: read from the unwarped view
        # at their projected spot.
        view, flat = Image.new("RGB", SIZE), Image.new("RGB", SIZE)
        fit = tilt.TiltFit("dc", self.prior, view, flat, 30, 20)
        seen = {}

        def fake_score(catalog, v, profile, loc, locks):
            seen[loc.marker] = (v, loc.x, loc.y)
            return {"status": "candidate"}

        with patch.object(self.engine, "_locate_flat_ultrawide", return_value=None), patch.object(
            self.engine.tilt, "locate", return_value=fit
        ), patch("engine.engine.score_location", side_effect=fake_score):
            result = self.engine.scan("auto", png(3440, 1440))
        self.assertEqual(result["map"], "dc")
        self.assertEqual(len(result["matrix"]), 3)
        pad = self.engine.TILT_PAD
        for loc in self.engine.profiles["dc"].locations:
            v, x, y = seen[loc.marker]
            if loc.role == AREA_LOOT:
                self.assertIs(v, flat)
                self.assertEqual((x, y), (loc.x, loc.y))
            else:
                # The upright view is padded so edge markers stay readable.
                self.assertEqual(v.size, (SIZE[0] + 2 * pad, SIZE[1] + 2 * pad))
                px, py = fit.project(loc.x, loc.y)
                np.testing.assert_allclose((x, y), (px + pad, py + pad))

    def test_flat_ultrawide_preferred_at_reference_geometry(self):
        # Zoomed-in city maps stay flat at ultrawide: when a 16:9 localiser
        # puts the map at the reference geometry, the tilt path is not used.
        view = Image.new("RGB", SIZE)
        flat = ("ny", view, {"matrix": [[1.0, 0, 0], [0, 1.0, 0]]})
        with patch.object(self.engine, "_locate_flat_ultrawide", return_value=flat), patch.object(
            self.engine.tilt, "locate"
        ) as locate, patch("engine.engine.score_location", return_value={"status": "candidate"}):
            result = self.engine.scan("auto", png(3440, 1440))
        locate.assert_not_called()
        self.assertEqual(result["map"], "ny")

    def test_near_reference(self):
        near = self.engine._near_reference
        self.assertTrue(near([[1.0, 0, 3], [0, 1.0, -2]], 1.0))
        self.assertTrue(near([[0.8, 0, 0.6], [0, 0.8, 0.3]], 2048 / 2560))  # hybrid, 2560 wide
        # A tilted D.C. map "recognised" by the hybrid at the wrong zoom.
        self.assertFalse(near([[0.727, 0, 126], [0, 0.727, 68]], 2048 / 2560))
        self.assertFalse(near([[1.0, 0, 40], [0, 1.0, 0]], 1.0))


def verdict(group, score, margin, *, name="item", faded=False, warnings=()):
    top = [
        dict(item_id=name, group=group, score=score),
        dict(item_id="runner", score=score - margin),
    ]
    return decide(top, [], warnings, faded=faded)


class RulesTest(unittest.TestCase):
    def test_brand_lead(self):
        # A clear leader (big margin) is trusted down to score 0.62 with a
        # margin of 0.12; below that margin or score it stays gated.
        for score, lead, expected in [
            (.62, .12, "candidate"), (.62, .1199, "unknown"), (.6199, .12, "unknown"),
            (.70, .1199, "unknown"), (.74, .08, "candidate"), (.74, .0799, "review"),
        ]:
            with self.subTest(score=score, lead=lead):
                self.assertEqual(verdict("brandsets", score, lead)["status"], expected)

    def test_weapon_thresholds(self):
        self.assertEqual(verdict("weapons", .92, .03)["status"], "candidate")
        self.assertEqual(verdict("weapons", .92, .0299)["status"], "review")
        self.assertEqual(verdict("weapons", .9199, .03)["status"], "review")
        self.assertEqual(verdict("weapons", .72, .10)["status"], "unknown")
        faint = verdict("weapons", .72, .10, faded=True)
        self.assertEqual(faint["status"], "candidate")
        self.assertEqual(faint["limits"], {"score": .72, "margin": .10})
        self.assertEqual(verdict("weapons", .73, .0999, faded=True)["status"], "unknown")
        self.assertEqual(verdict("gear", .73, .20, faded=True)["status"], "unknown")

    def test_distinct_gearsets(self):
        for name in ("emberengine", "fieldgeneral"):
            self.assertEqual(verdict("gearsets", .94, .20, name=name)["item_id"], name)

    def test_gearset_clear_leader(self):
        # Gearsets share the brandsets "clear leader" fallback: trusted down to
        # 0.62 with a 0.12 margin, gated below either.
        self.assertEqual(verdict("gearsets", .70, .12)["status"], "candidate")
        self.assertEqual(verdict("gearsets", .70, .1199)["status"], "unknown")
        self.assertEqual(verdict("gearsets", .6199, .12)["status"], "unknown")

    def test_uncertain_lock_forces_review(self):
        warnings, info = lock_flags({"found": False, "score": .75, "contrast": 100}, None)
        self.assertFalse(info["masked"])
        result = verdict("brandsets", .67, .23, warnings=warnings)
        self.assertEqual(result["status"], "review")
        self.assertIsNone(result["item_id"])


class EngineTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.engine = ScanEngine()
        cls.addClassCleanup(cls.engine._pool.shutdown)

    def test_packaged_data(self):
        self.assertEqual(len(self.engine.catalog), 83)
        self.assertFalse(self.engine.catalog.info["missing"])
        counts = {key: len(m.locations) for key, m in self.engine.profiles.items()}
        self.assertEqual(counts, {"dc": 40, "ny": 9, "bk": 9, "cp": 9})
        for name, aligner in self.engine.aligners.items():
            self.assertEqual(aligner.desc.shape, (len(aligner.points), 128))
            self.assertEqual(aligner.config.normalize_light, name != "dc")
        self.assertLess(self.engine.aligners["cp"].min_span[0], 450)
        # D.C. keeps plain landmarks as its primary path but gains a
        # local_contrast rescue aligner for very dim shots; cities do not.
        self.assertTrue(self.engine.aligners["dc"].config.light_fallback)
        self.assertTrue(self.engine.aligners["dc"]._fallback.config.normalize_light)
        for city in ("ny", "bk", "cp"):
            self.assertIsNone(self.engine.aligners[city]._fallback)

    def test_localizer_off_when_emptied(self):
        # HYBRID_MODEL="" is the explicit opt-out: force classic SIFT alignment
        # even when the shipped model is present.
        with patch.dict(os.environ, {"HYBRID_MODEL": ""}):
            eng = ScanEngine()
            eng._pool.shutdown()
            self.assertIsNone(eng.localizer)

    def test_localizer_bad_model_degrades_to_sift(self):
        # A missing/unloadable model must degrade to SIFT, never take the
        # service down.
        with patch.dict(os.environ, {"HYBRID_MODEL": "does-not-exist.onnx"}):
            eng = ScanEngine()
            eng._pool.shutdown()
            self.assertIsNone(eng.localizer)

    def test_lighting_affects_geometry_only(self):
        view = Image.new("RGB", SIZE, (80, 120, 110))
        gray = np.asarray(local_contrast(view.convert("L")))
        self.assertTrue(np.all(np.abs(gray.astype(float) - 128) <= 1))
        aligner = self.engine.aligners["bk"]
        # Feed exact matches with a full-width spread to test the RGB return path.
        with patch("engine.alignment.detect_features", return_value=(aligner.points, aligner.desc)):
            aligned, _ = aligner.align(view)
        self.assertEqual(aligned.getpixel((100, 100)), (80, 120, 110))

    def test_ambiguous_map_rejected(self):
        with patch("engine.alignment.Aligner.prepare") as prepare, patch(
            "engine.alignment.Aligner.align", return_value=(None, {})
        ):
            with self.assertRaisesRegex(ValueError, "Multiple maps"):
                self.engine.detect(Image.new("RGB", SIZE))
            self.assertEqual(prepare.call_count, 6)  # D.C. plus five shared city zooms

    def test_mission_lock(self):
        catalog = self.engine.catalog
        idx = next(i for i, item in enumerate(catalog.items) if item["item_id"] == "urbanlookout")
        icon = catalog.bank[idx * len(SIZES) + SIZES.index(36)].reshape(40, 40)
        template, mask = load_lock()
        loc = Location("1", 64, 64, ACTIVITY, 36, False)

        def score(offset=None):
            field = np.full((128, 128, 3), 70, dtype=np.float32)
            field[44:84, 44:84] += icon[..., None] * (185 / 255)
            if offset:
                height, width = template.shape
                x = 64 + offset[0] - width // 2
                y = 64 + offset[1] - height // 2
                cell = field[y:y+height, x:x+width]
                cell[mask] = template[mask, None]
            view = Image.fromarray(field.astype(np.uint8))
            return score_location(catalog, view, self.engine.profiles["dc"], loc, self.engine.locks)

        self.assertNotIn("lock", score())
        corner = score((12, -13))
        self.assertTrue(corner["lock"]["masked"])
        self.assertIn("Lock", corner["masked"])
        self.assertEqual(corner["item_id"], "urbanlookout")
        center = score((4, -4))
        self.assertGreater(center["lock"]["covered"], .25)
        self.assertNotEqual(center["status"], "candidate")
        self.assertTrue(center["warnings"])
