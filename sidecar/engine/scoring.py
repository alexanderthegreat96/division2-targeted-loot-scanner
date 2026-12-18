"""Scoring a single location: extract a patch, correlate, rank, and decide.

This replaces the two historical copies of the loop (V18 ``Scanner.compare``
and V19 ``score_map``) with one path. Everything that used to differ between
the D.C. engine and the city maps now comes off the :class:`Location` /
:class:`MapProfile`: which green channel to use, which correlation mode, and
which neighbours to mask.
"""

import numpy as np
from PIL import Image

from .catalog import read_json
from .kernels import masked_corr, plain_corr, soft_corr
from .paths import DATA
from .profiles import AREA_LOOT, Location, MapProfile

RULES = read_json(DATA / "rules.json")
# These two gearsets are drawn with the same in-game map icon.
SHARED = {"emberengine", "fieldgeneral"}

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


def score_location(catalog, view: Image.Image, profile: MapProfile, loc: Location):
    """Return (top-3 candidates, masked-neighbour labels) for one location."""
    ch = extract_fields(view, loc)
    raw = np.lib.stride_tricks.sliding_window_view(ch, (40, 40), axis=(1, 2)).reshape(
        162, 1600
    )

    area = loc.role == AREA_LOOT
    center_mask = None
    if area:
        weight, masked = profile.area_mask(loc)
        if masked:
            corr = masked_corr(raw, catalog.bank, weight)
            center_mask = weight
        else:
            corr = plain_corr(raw, catalog.norm)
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

    top = _top_candidates(scores, catalog.items, profile.sort_kind)
    return top, masked


def _top_candidates(scores: np.ndarray, items: list, sort_kind: str) -> list:
    top = []
    for idx in np.argsort(-scores, kind=sort_kind)[:3]:
        candidate = {k: items[idx][k] for k in TOP_FIELDS}
        top.append(dict(**candidate, score=round(float(np.clip(scores[idx], 0, 1)), 4)))
    return top


def decide(top: list, similar: list) -> dict:
    """Turn the top-3 candidates into a verdict. Preserved from the V18 engine.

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
    weak = a["score"] < rule["score"]
    shared = a["item_id"] in SHARED
    options = set(SHARED) if shared else set()
    for pair in similar:
        if a["item_id"] in pair["ids"]:
            options.update(pair["ids"])
    if weak:
        flags.append("Weak signal")
    if margin < gap:
        flags.append("Top scores are too close")
    if shared:
        flags.append(
            "Ember Engine and Field General share a map icon. Check the set in the game."
        )
    elif options:
        flags.append("Nearly identical templates")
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
        limits=dict(score=rule["score"], margin=gap),
        manual_change=False,
        selected_key=item.get("item_id"),
    )
