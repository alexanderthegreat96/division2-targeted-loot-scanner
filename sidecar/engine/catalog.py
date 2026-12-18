"""The icon catalog: turns the on-disk asset library into a template bank.

Every lootable item has an icon somewhere under ``assets/division2``. For each
icon we build a small stack of blurred, multi-size greyscale templates (the
"bank") that the scorer slides across the map. The heavy per-icon work is
content-addressed and cached on disk, so startup is fast after the first run.

The numerical template construction (``_templates``) and the near-duplicate
detection are preserved verbatim from the V18 engine; only the surrounding
bookkeeping has been turned into a class.
"""

import hashlib
import io
import re
import tempfile
import unicodedata
from pathlib import Path

import numpy as np
import resvg_py
from PIL import Image, ImageFilter, ImageOps

from .paths import ASSETS, DATA

GROUPS = ("brandsets", "gearsets", "gear", "weapons")
SIZES = (32, 34, 36, 38, 40, 42, 44)
CACHE_SUFFIX = ".templates-1.npz"
DUPLICATE_THRESHOLD = 0.965  # cosine similarity above which two icons are "similar"


def read_json(file) -> object:
    import json

    return json.loads(Path(file).read_text(encoding="utf-8-sig"))


def _slug(s: str) -> str:
    return re.sub("[^a-z0-9]", "", unicodedata.normalize("NFKD", s.lower()))


def _decode_icon(data: bytes, ext: str):
    """Return (square greyscale mask, metadata, PNG preview) for one icon file."""
    if ext == ".svg":
        data = resvg_py.svg_to_bytes(svg_string=data.decode("utf-8-sig"), width=512)
    with Image.open(io.BytesIO(data)) as im:
        if max(im.size) > 4096:
            raise ValueError("Icon too large")
        rgba = im.convert("RGBA")
    mask = rgba.getchannel("A")
    opaque = mask.getextrema()[0] > 240
    if opaque:
        mask = rgba.convert("L")
        if mask.getpixel((0, 0)) > 128:
            mask = ImageOps.invert(mask)
    if np.ptp(np.asarray(mask)) < 32:
        raise ValueError("No contrast")
    mask = ImageOps.autocontrast(mask)
    box = mask.point(lambda n: 255 if n > 15 else 0).getbbox()
    # Retain intentional in-game padding. Center non-square canvases.
    side = max(mask.size)
    square = Image.new("L", (side, side))
    square.paste(mask, ((side - mask.width) // 2, (side - mask.height) // 2))
    if max(box[2] - box[0], box[3] - box[1]) < side * 0.5:
        square = ImageOps.pad(mask.crop(box), (side, side), color=0)
    meta = dict(
        size=list(mask.size),
        bounds=list(box),
        source="luma" if opaque else "alpha",
        coverage=round(float(np.asarray(mask).mean() / 255), 5),
    )
    preview = io.BytesIO()
    rgba.thumbnail((160, 160))
    rgba.save(preview, "PNG")
    return square, meta, preview.getvalue()


def _templates(mask: Image.Image) -> np.ndarray:
    """Blur the icon at each reference size onto a 40x40 canvas; return a stack."""
    bank = []
    for size in SIZES:
        canvas = Image.new("L", (40, 40))
        canvas.paste(
            mask.resize((size, size), Image.Resampling.LANCZOS), ((40 - size) // 2,) * 2
        )
        bank.append(
            np.asarray(
                canvas.filter(ImageFilter.GaussianBlur(0.52)), np.float32
            ).ravel()
        )
    return np.stack(bank)


class Catalog:
    """All known icons plus the template bank the scorer matches against.

    Attributes:
        items:    list of icon dicts (item_id, group, name, asset, ...)
        bank:     (len(items)*len(SIZES), 1600) raw template matrix
        norm:     the same bank, mean-centered and L2-normalized per row
        color:    bool-ish array, 1 where the icon is a gearset (second channel)
        similar:  near-duplicate icon pairs
        previews: {item_id: PNG bytes}
        info:     the full discovery report (missing/issues/counts/...)
    """

    def __init__(self, assets: Path = ASSETS, cache: Path | None = None):
        if cache is None:
            cache = DATA / ".cache"
        self.info, self.bank, self.norm, self.previews = self._discover(assets, cache)
        self.items = self.info["items"]
        self.similar = self.info["similar"]
        self.color = np.array([int(i["group"] == "gearsets") for i in self.items])

    def __len__(self) -> int:
        return len(self.items)

    def _discover(self, root: Path, cache: Path | None):
        catalog = read_json(root / "division2-assets.json")
        labels = read_json(DATA / "labels.json")
        aliases = {_slug(k): v for k, v in read_json(DATA / "aliases.json").items()}
        aliases.update({_slug(v): k for k, v in labels.items()})
        icons, issues, skipped = [], [], []
        previews, banks, hashes = {}, [], {}
        if cache:
            cache.mkdir(exist_ok=True, parents=True)
        for group in GROUPS:
            bykey = {i["id"]: i for i in catalog[group]}
            files = sorted(p for p in (root / group).rglob("*") if p.is_file())
            files.sort(
                key=lambda p: p.name != Path(bykey.get(p.stem, {}).get("icon", "")).name
            )
            for p in files:
                rel = p.relative_to(root).as_posix()
                if re.search("_(4pc|chest|backpack)$", p.stem, re.I):
                    skipped.append(rel)
                    continue
                key = _slug(p.stem)
                if key not in bykey:
                    key = aliases.get(key, key)
                if key not in bykey:
                    key = next(
                        (k for k, item in bykey.items() if item["icon"].endswith("/" + rel)),
                        None,
                    )
                if key is None:
                    issues.append(rel + " · no catalog ID")
                    continue
                if key in previews:
                    issues.append(rel + " · duplicate ID " + key)
                    continue
                try:
                    ext = p.suffix.lower()
                    if ext not in (".png", ".webp", ".svg"):
                        raise ValueError("Unsupported icon format")
                    data = p.read_bytes()
                    sha = hashlib.sha256(data).hexdigest()
                    dest = cache / (sha + ext + CACHE_SUFFIX) if cache else None
                    mask, meta, preview = _decode_icon(data, ext)
                    bank = self._cached_bank(dest)
                    if bank is None:
                        bank = _templates(mask)
                        self._store_bank(dest, bank, cache)
                    if sha in hashes:
                        issues.append(rel + " · identical file to " + hashes[sha])
                    hashes[sha] = rel
                    icons.append(
                        dict(
                            item_id=key,
                            group=group,
                            name=labels.get(key, bykey[key]["name"]),
                            asset="/assets/division2/" + rel,
                            sha256=sha,
                            **meta,
                        )
                    )
                    previews[key] = preview
                    banks.append(bank)
                except Exception as exc:  # noqa: BLE001 - reported, not fatal
                    issues.append(rel + " · " + str(exc).replace(str(root), ""))
        if len(icons) < 3:
            raise ValueError("At least three valid templates are required.")
        missing = sorted({i["id"] for g in GROUPS for i in catalog[g]} - previews.keys())
        bank = np.concatenate(banks)
        norm = self._normalize_rows(bank)
        info = dict(
            items=icons,
            missing=missing,
            issues=issues,
            similar=self._similar_pairs(icons, norm),
            ignored_talents=skipped,
            counts={g: sum(i["group"] == g for i in icons) for g in GROUPS},
        )
        return info, bank, norm, previews

    @staticmethod
    def _cached_bank(dest: Path | None) -> np.ndarray | None:
        if not (dest and dest.exists()):
            return None
        try:
            with np.load(dest, allow_pickle=False) as archive:
                a = archive["bank"]
                if a.shape == (len(SIZES), 1600) and np.isfinite(a).all():
                    return a
        except Exception:  # noqa: BLE001 - corrupt cache entry, rebuild it
            pass
        return None

    @staticmethod
    def _store_bank(dest: Path | None, bank: np.ndarray, cache: Path | None):
        if not dest:
            return
        with tempfile.NamedTemporaryFile(dir=cache, delete=False) as f:
            np.savez_compressed(f, bank=bank)
        Path(f.name).replace(dest)

    @staticmethod
    def _normalize_rows(bank: np.ndarray) -> np.ndarray:
        centered = bank - bank.mean(axis=1, keepdims=True)
        return centered / np.maximum(
            np.linalg.norm(centered, axis=1, keepdims=True), 1e-6
        )

    @staticmethod
    def _similar_pairs(icons: list, norm: np.ndarray) -> list:
        n = len(icons)
        sim = (norm @ norm.T).reshape(n, len(SIZES), n, -1).max(axis=(1, 3))
        return [
            dict(
                ids=[icons[i]["item_id"], icons[j]["item_id"]],
                score=round(float(sim[i, j]), 5),
            )
            for i, j in zip(*np.where(np.triu(sim, 1) >= DUPLICATE_THRESHOLD))
        ]
