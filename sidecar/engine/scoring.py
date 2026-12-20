"""Scoring a single location: extract a patch, correlate, rank, and decide.

This replaces the two historical copies of the loop (V18 ``Scanner.compare``
and V19 ``score_map``) with one path. Everything that used to differ between
the D.C. engine and the city maps now comes off the :class:`Location` /
:class:`MapProfile`: which green channel to use, which correlation mode, and
which neighbours to mask.
"""

import numpy as np
from PIL import Image

from .catalog import SIZES, read_json
from .lock import LockFinder, covered_share, lock_flags
from .kernels import masked_corr, plain_corr, soft_corr
from .paths import DATA
from .profiles import AREA_LOOT, Location, MapProfile

RULES = read_json(DATA / "rules.json")
TOP_FIELDS = ("item_id", "name", "group", "asset")


def extract_fields(view: Image.Image, loc: Location) -> np.ndarray:
    """Sample a 48x48, 2-channel (white, green) patch centred on ``loc``.

    ``view`` is the canonical 2048x1152 image. The white channel captures the
    bright icon glyph; the green channel captures the loot colour, optionally
    suppressing cyan mission markers that would otherwise read as green.
    """
    half = loc.unit * 24 / 36
    cx, cy = loc.x + 0.5, loc.y + 0.5
    patch = view.resize(
        (48, 48), Image.Resampling.BICUBIC, box=(cx - half, cy - half, cx + half, cy + half)
    )
    r, g, b = np.asarray(patch, np.float32).transpose(2, 0, 1)
    light = np.minimum(np.minimum(r, g), b)
    white = np.clip(light - np.percentile(light, 55) - 10, 0, 195)
    contrast = g - 0.72 * r - 0.28 * b - 12
    if loc.suppress_cyan:
        green = np.clip(np.minimum(contrast, 2 * (g - b)), 0, 180)
    else:
        green = np.clip(contrast, 0, 180)
    return np.stack([white, green])


def score_location(catalog, view: Image.Image, profile: MapProfile, loc: Location, locks: LockFinder):
    """Score a location, including any lock warnings in the verdict."""
    ch = extract_fields(view, loc)
    raw = np.lib.stride_tricks.sliding_window_view(ch, (40, 40), axis=(1, 2)).reshape(
        162, 1600
    )

    area = loc.role == AREA_LOOT
    lock = None if area else locks.find(view, loc.x, loc.y, loc.step)
    center_mask = None
    if area:
        weight, masked = profile.area_mask(loc)
        if masked:
            corr = masked_corr(raw, catalog.bank, weight)
            center_mask = weight
        else:
            corr = plain_corr(raw, catalog.norm)
    elif lock is not None and lock["found"]:
        weight = (~lock["hidden"]).astype("f")
        if loc.lock_weight is not None:
            weight *= loc.lock_weight
        corr = masked_corr(raw, catalog.bank, weight)
        center_mask = weight > 0
        masked = [*loc.soft_labels, "Lock"]
    elif loc.soft_weight is not None:
        corr = soft_corr(raw, catalog.bank, loc.soft_weight)
        masked = list(loc.soft_labels)
    else:
        corr = plain_corr(raw, catalog.norm)
        masked = []

    scores = corr.reshape(2, 81, len(catalog), -1).max(axis=(1, 3))
    center = ch[:, 5:-5, 5:-5]
    if center_mask is not None:
        center = center[:, center_mask[5:-5, 5:-5]]
    strength = np.percentile(center.reshape(2, -1), 96, axis=1)
    scores *= np.clip(strength[:, None] / (28 if area else 75), 0, 1)
    scores = scores[catalog.color, np.arange(len(catalog))]

    order = np.argsort(-scores, kind=profile.sort_kind)[:3]
    covered = None
    if lock is not None and lock["found"]:
        best = int(order[0])
        covered = covered_share(
            corr, catalog.bank, len(SIZES), best, catalog.color[best], lock["hidden"]
        )
    warnings, summary = lock_flags(lock, covered)
    top = []
    for idx in order:
        candidate = {k: catalog.items[idx][k] for k in TOP_FIELDS}
        top.append(dict(**candidate, score=round(float(np.clip(scores[idx], 0, 1)), 4)))
    decision = decide(top, catalog.similar, warnings, faded=loc.faded)
    if summary:
        decision["lock"] = summary
    return profile.build_row(loc, top, masked, decision)


def decide(top: list, similar: list, warnings=(), *, faded=False) -> dict:
    """Turn the top-3 candidates into a verdict.

    Statuses: ``candidate`` (confident), ``review`` (flagged but usable),
    ``ambiguous`` (near-identical alternatives), ``unknown`` (too weak).
    """
    a, b = top[:2]
    rule = RULES[a["group"]]
    margin = round(a["score"] - b["score"], 4)
    gap = (
        rule["strong_margin"]
        if a["score"] >= rule.get("strong_score", 2)
        else rule["margin"]
    )
    flags = []
    least = rule["score"]
    # Faint D.C. area weapons and clear brand leaders need a larger lead
    # to offset their lower score. Never relax the lead for a normal match.
    fallback = rule.get("clear") or (rule.get("faded") if faded else None)
    if fallback and fallback["score"] <= a["score"] < least and margin >= fallback["margin"]:
        least, gap = fallback["score"], fallback["margin"]
    weak = a["score"] < least
    options = set()
    for pair in similar:
        if a["item_id"] in pair["ids"]:
            options.update(pair["ids"])
    if weak:
        flags.append("Weak signal")
    if margin < gap:
        flags.append("Top scores are too close")
    if options:
        flags.append("Nearly identical templates")
    flags.extend(warnings)
    status = (
        "unknown"
        if weak
        else "ambiguous"
        if options
        else "review"
        if flags
        else "candidate"
    )
    item = a if status == "candidate" else {}
    return dict(
        status=status,
        warnings=flags,
        margin=margin,
        score=a["score"],
        alternatives=sorted(options),
        item_id=item.get("item_id"),
        loot=item.get("name"),
        asset=item.get("asset"),
        limits=dict(score=least, margin=gap),
        manual_change=False,
        selected_key=item.get("item_id"),
    )
