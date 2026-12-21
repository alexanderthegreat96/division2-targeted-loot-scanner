"""From sidecar, run python -m unittest discover -s tests."""

import os
import unittest
from unittest.mock import patch

import numpy as np
from PIL import Image

from engine import ScanEngine
from engine.alignment import SIZE, local_contrast
from engine.catalog import SIZES
from engine.lock import load_lock, lock_flags
from engine.profiles import ACTIVITY, Location
from engine.scoring import decide, score_location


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
