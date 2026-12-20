"""Lock overlay of locked missions and strongholds.

A clear match masks the padlock before scoring. A doubtful match adds
a warning. The search grid scales with the mission icon on each map.
The reference comes from three real, locked Manning National Zoo markers.
See calibration/README.md for the reference format.
"""

import cv2 as cv
import numpy as np
from PIL import Image

from .paths import DATA

LOCK_FILE = DATA / "lock.npz"
GRID = 64  # Search grid around a marker; its central 48 x 48 pixels are the comparison field.
SCALES = tuple(round(0.84 + 0.04 * i, 2) for i in range(12))  # 0.84 to 1.28 of the reference lock
LOCK_SCORE = 0.80  # Reliable lock: masked NCC with the reference (real locks >= 0.87, others <= 0.66).
DOUBT_SCORE = 0.70  # Between DOUBT_SCORE and LOCK_SCORE: no mask, but no automatic confirmation.
LOCK_CONTRAST = 50  # White body vs. outline and keyhole, in grey levels (real locks >= 108).
GROW = 1  # Extra pixels hidden around the lock for its anti-aliased edge and JPEG ringing.
MAX_COVERED = 0.25  # Share of the matched icon's ink under the lock that still allows auto confirmation.
# Where the lock's centre may be, relative to the marker in reference pixels (D.C. missions: 1 px).
REGION_X = (-1, 28)
REGION_Y = (-27, 3)
# Reference crop around the lock, relative to the marker (rows, columns) at the calibration marker.
CALIBRATION_BOX = (-18, -2, 3, 17)


def light(view, x, y, unit):
    """Min-RGB channel of the GRID x GRID area around (x, y); one pixel = unit view pixels."""
    half = GRID / 2 * unit
    patch = view.resize(
        (GRID, GRID), Image.Resampling.BICUBIC, box=(x + 0.5 - half, y + 0.5 - half, x + 0.5 + half, y + 0.5 + half)
    )
    return np.asarray(patch, np.float32).min(2)


def calibrate_lock(views):
    """Reference lock from overlay views of one locked marker: [(view, x, y), ...] at unit 1."""
    r0, r1, c0, c1 = (n + GRID // 2 for n in CALIBRATION_BOX)
    template = np.mean([light(view, x, y, 1.0)[r0:r1, c0:c1] for view, x, y in views], axis=0)
    white = template > 150
    if white.sum() < 60:
        raise ValueError("No lock in the calibration crop")
    mask = cv.dilate(white.astype(np.uint8), np.ones((3, 3), np.uint8)).astype(bool)
    return template.astype(np.float32), mask


def load_lock():
    with np.load(LOCK_FILE, allow_pickle=False) as data:
        template = data["template"].astype(np.float32)
        mask = data["mask"].astype(bool)
    if template.shape != mask.shape or not np.isfinite(template).all() or mask.sum() < 60:
        raise ValueError("Invalid lock reference")
    return template, mask


class LockFinder:
    def __init__(self):
        template, mask = load_lock()
        self.variants = []
        for scale in SCALES:
            size = (round(template.shape[1] * scale), round(template.shape[0] * scale))
            t = cv.resize(template, size, interpolation=cv.INTER_LINEAR)
            m = cv.resize(mask.astype(np.float32), size, interpolation=cv.INTER_LINEAR) > 0.5
            white = (t > 150) & m
            w = m.astype(np.float32)
            tc = (t - (t * w).sum() / w.sum()) * w
            tc /= np.linalg.norm(tc)
            self.variants.append((scale, tc, m, white, w))

    def find(self, view, x, y, unit=1.0):
        """Best lock match near a marker. unit: view pixels per reference pixel."""
        patch = light(view, x, y, unit)
        best = None
        for scale, tc, m, white, w in self.variants:
            th, tw = m.shape
            ya, yb = GRID // 2 + REGION_Y[0] - th // 2, GRID // 2 + REGION_Y[1] - th // 2
            xa, xb = GRID // 2 + REGION_X[0] - tw // 2, GRID // 2 + REGION_X[1] - tw // 2
            win = np.lib.stride_tricks.sliding_window_view(patch, (th, tw))[
                max(ya, 0):yb, max(xa, 0):xb
            ]
            n = w.sum()
            s1 = np.tensordot(win, w, axes=2)
            s2 = np.tensordot(win * win, w, axes=2)
            var = np.maximum(s2 - s1 * s1 / n, 1e-6)
            ncc = np.tensordot(win, tc, axes=2) / np.sqrt(var)
            ncc[var < 25 * n] = -1  # flat areas (std < 5 grey levels) are no lock
            iy, ix = np.unravel_index(int(np.argmax(ncc)), ncc.shape)
            score = float(ncc[iy, ix])
            if best is None or score > best["score"]:
                top, left = iy + max(ya, 0), ix + max(xa, 0)
                cell = patch[top : top + th, left : left + tw]
                contrast = float(cell[white].mean() - cell[m & ~white].mean())
                best = dict(score=score, scale=scale, top=int(top), left=int(left), contrast=contrast, mask=m)
        found = best["score"] >= LOCK_SCORE and best["contrast"] >= LOCK_CONTRAST
        doubt = not found and best["score"] >= DOUBT_SCORE
        if not (found or doubt):
            return None
        hidden = np.zeros((GRID, GRID), bool)
        th, tw = best["mask"].shape
        hidden[best["top"] : best["top"] + th, best["left"] : best["left"] + tw] = best["mask"]
        if GROW:
            hidden = cv.dilate(hidden.astype(np.uint8), np.ones((2 * GROW + 1,) * 2, np.uint8)).astype(bool)
        edge = (GRID - 48) // 2
        return dict(
            found=found,
            score=round(best["score"], 4),
            contrast=round(best["contrast"], 1),
            scale=best["scale"],
            # Lock centre in view pixels (for debug output and crops).
            x=round(x + (best["left"] + tw / 2 - GRID / 2) * unit, 1),
            y=round(y + (best["top"] + th / 2 - GRID / 2) * unit, 1),
            hidden=hidden[edge : edge + 48, edge : edge + 48] if found else None,
        )


def covered_share(corr, bank, sizes, item, channel, hidden):
    """Share of the matched template's ink (best offset and size of one item) under the lock."""
    c = corr.reshape(2, 81, -1, sizes)[channel, :, item, :]
    offset, size = np.unravel_index(int(np.argmax(c)), c.shape)
    oy, ox = divmod(int(offset), 9)
    template = bank[item * sizes + size].reshape(40, 40)
    ink = template.sum()
    return float((template * hidden[oy : oy + 40, ox : ox + 40]).sum() / ink) if ink > 0 else 1.0


def lock_flags(lock, covered):
    """Warnings for a lock (they stop the automatic confirmation) and the row's lock summary."""
    if lock is None:
        return [], None
    if not lock["found"]:
        return ["Possible lock icon over the loot. Check the loot in the game."], dict(
            masked=False, score=lock["score"], contrast=lock["contrast"]
        )
    flags = []
    if covered is not None and covered > MAX_COVERED:
        flags.append("A lock covers too much of the icon. Check the loot in the game.")
    return flags, dict(
        masked=True,
        score=lock["score"],
        contrast=lock["contrast"],
        scale=lock["scale"],
        hidden_px=int(lock["hidden"].sum()),
        covered=None if covered is None else round(covered, 3),
        x=lock["x"],
        y=lock["y"],
    )
