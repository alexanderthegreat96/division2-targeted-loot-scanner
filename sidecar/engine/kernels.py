"""Masked normalized cross-correlation primitives.

These are the numerical heart of the matcher and are preserved byte-for-byte
from the V17/V18 engine. Three correlation modes exist, chosen per location:

* :func:`plain_corr`  — no masking; a straight normalized correlation.
* :func:`masked_corr` — a distinct mask per sliding offset (an overlapping
  activity icon is cut out of the district patch it intrudes on).
* :func:`soft_corr`   — one soft weight shared by every offset, used for the
  two adjacent Pentagon missions in D.C.

``raw`` is always the sliding-window view of a 2-channel 48x48 field, shaped
(2*81, 1600): two colour channels, 81 window offsets, 40x40 pixels flattened.
"""

import numpy as np


def normalize(a: np.ndarray) -> np.ndarray:
    """Mean-center each row and scale to unit L2 norm."""
    a = a - a.mean(-1, keepdims=True)
    return a / np.maximum(np.linalg.norm(a, axis=-1, keepdims=True), 1e-6)


def plain_corr(raw: np.ndarray, norm_bank: np.ndarray) -> np.ndarray:
    """Unmasked normalized correlation of every window against every template."""
    return normalize(raw) @ norm_bank.T


def masked_corr(raw: np.ndarray, bank: np.ndarray, weight: np.ndarray) -> np.ndarray:
    """Weighted NCC with a distinct mask for each sliding offset.

    ``weight`` is a 48x48 array; it is itself slid into 81 overlapping 40x40
    masks so each comparison window excludes exactly the intruding pixels.
    """
    weights = np.lib.stride_tricks.sliding_window_view(
        weight.astype("f"), (40, 40)
    ).reshape(81, 1600)
    n = weights.sum(1, keepdims=True)
    sb = weights @ bank.T
    vb = np.maximum(0, weights @ (bank**2).T - sb**2 / n)
    out = []
    for channel in raw.reshape(2, 81, 1600):
        a = channel * weights
        sa = a.sum(1, keepdims=True)
        va = np.maximum(0, (a * channel).sum(1, keepdims=True) - sa**2 / n)
        cov = a @ bank.T - sa * sb / n
        denom = np.sqrt(va * vb)
        out.append(np.divide(cov, denom, out=np.zeros_like(cov), where=denom > 1e-4))
    return np.vstack(out)


def soft_corr(raw: np.ndarray, bank: np.ndarray, weight: np.ndarray) -> np.ndarray:
    """Weighted normalized correlation with one soft weight for all offsets.

    ``weight`` is a flat 1600-vector applied identically to every window and to
    every template, down-weighting (rather than hard-cutting) a neighbour.
    """

    def weighted(m):
        x = (m - (m @ weight)[:, None] / weight.sum()) * np.sqrt(weight)
        return x / np.maximum(np.linalg.norm(x, axis=1, keepdims=True), 1e-6)

    return weighted(raw) @ weighted(bank).T
