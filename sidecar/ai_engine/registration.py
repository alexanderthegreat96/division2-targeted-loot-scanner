"""Phase C — point-set registration: detected markers -> map layout.

The implementation now lives in the sidecar as the single production source
(``engine.localize``). This module re-exports it so the research scripts keep
working, and still carries the synthetic self-test that validates map ID and
marker naming under noise / drop / zoom-pan.
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # sidecar/
from engine.localize import (  # noqa: E402,F401
    MATCH_RADIUS,
    MAX_ITERS,
    VIEW_H,
    VIEW_W,
    _fit,
    _icp,
    reference,
    register,
)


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
    print("\nmap discrimination (feed each map's dets, must pick itself):")
    for mid in profiles:
        dets, _ = synth(mid, noise=0.01)
        picked, inl, _, _ = register(dets, profiles)
        print(f"  {mid} dets -> {picked} ({inl} inliers)  {'OK' if picked == mid else 'WARN'}")
    print("\nRESULT:", "ALL OK" if ok else "SOME WARN")
