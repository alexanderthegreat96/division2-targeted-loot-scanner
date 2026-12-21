"""Phase C — point-set registration: detected markers -> map layout.

The hybrid's geometry step, replacing SIFT alignment. Given marker detections
(centres + class) from the detector, fit each map's known layout to them and
pick the best match. It identifies the map and names every detected marker, and
is inherently resolution/zoom independent because it fits the *constellation* of
markers rather than trusting fixed pixels.

Everything is in normalised [0,1] coordinates: a marker's fractional position on
the screen ≈ its fractional position in the 2048×1152 reference view, so the fit
is near-identity for on-map markers and ICP converges in a couple of iterations.

The downstream step (not here) crops each detected marker's icon and runs the
existing template matcher — so loot identity never becomes a learned component.
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "sidecar"))
from engine.profiles import AREA_LOOT  # noqa: E402

VIEW_W, VIEW_H = 2048, 1152
MATCH_RADIUS = 0.035   # normalised distance that counts as a match
MAX_ITERS = 12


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
# self-test: feed the engine's own marker positions as "perfect" detections
# (optionally perturbed) and confirm registration recovers map + names.
# --------------------------------------------------------------------------
if __name__ == "__main__":
    from engine import ScanEngine

    eng = ScanEngine()
    profiles = eng.profiles

    def synth(map_id, noise=0.0, drop=0, shift=(0.0, 0.0), rng=None):
        rng = rng or np.random.default_rng(0)
        ref = reference(profiles[map_id])
        dets, truth = [], []
        for nx, ny, cls, marker, name in ref:
            dets.append((nx + shift[0] + rng.normal(0, noise),
                         ny + shift[1] + rng.normal(0, noise), cls))
            truth.append((marker, name))
        if drop:
            keep = sorted(rng.choice(len(dets), len(dets) - drop, replace=False))
            dets = [dets[i] for i in keep]
            truth = [truth[i] for i in keep]
        return dets, truth

    print("map  scenario                 -> picked  inliers  correctly-named")
    print("-" * 70)
    ok = True
    for mid in profiles:
        for label, kw in [("perfect", {}), ("noise 0.01", {"noise": 0.01}),
                          ("noise 0.02 + drop 2", {"noise": 0.02, "drop": 2}),
                          ("shifted (zoom/pan)", {"shift": (0.03, -0.02), "noise": 0.005})]:
            dets, truth = synth(mid, **kw)
            picked, inl, named, _ = register(dets, profiles)
            correct = sum(1 for j, (m, n) in named.items() if j < len(truth) and truth[j][0] == m)
            flag = "OK" if picked == mid and correct == len(truth) else "WARN"
            ok &= flag == "OK"
            print(f"{mid:<4} {label:<24} -> {picked:<6} {inl:>3}/{len(dets):<3}  {correct}/{len(truth)}  {flag}")
        # cross-map: can DC detections be mistaken for a city, or vice-versa?
    print("\nmap discrimination (feed each map's dets, must pick itself):")
    for mid in profiles:
        dets, _ = synth(mid, noise=0.01)
        picked, inl, _, _ = register(dets, profiles)
        print(f"  {mid} dets -> {picked} ({inl} inliers)  {'OK' if picked == mid else 'WARN'}")
    print("\nRESULT:", "ALL OK" if ok else "SOME WARN")
