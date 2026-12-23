"""Decoding and validation of uploaded screenshots.

A screenshot must be a single frame no larger than 9.5 megapixels / 5120 px
per side. The scanner is calibrated against the in-game full-map view at 16:9.
Wider screenshots (21:9, 32:9, or a windowed capture in between) are accepted:
the game keeps the 16:9 HUD and map centred and only shows extra width at the
sides, so we centre-crop them back to 16:9. After cropping, the image must be
at least 1280x720. Anything else is rejected early with a user-facing message.
"""

import io

from PIL import Image, ImageOps

MAX_BYTES = 24 * 1024 * 1024  # 24 MiB
MAX_SIDE = 5120  # 32:9 at 5120x1440
MAX_PIXELS = 9_500_000
MIN_WIDTH = 1280
ASPECT = 16 / 9
MAX_ASPECT = 32 / 9  # super-ultrawide
ASPECT_TOLERANCE = 0.01  # how far below 16:9 / above 32:9 we still accept


def to_16_9(img: Image.Image) -> Image.Image:
    """Centre-crop a wider-than-16:9 image to 16:9; pass 16:9 through."""
    width = round(img.height * ASPECT)
    if img.width <= width:
        return img
    left = (img.width - width) // 2
    return img.crop((left, 0, left + width, img.height))


def is_ultrawide(img: Image.Image) -> bool:
    """True when ``img`` came from ``decode`` of a wider-than-16:9 screenshot.

    The game draws the map with a tilted camera at those widths, so the engine
    locates it with ``engine.tilt`` instead of the flat 16:9 alignment.
    """
    source = img.info.get("source_size", img.size)
    return source[0] / source[1] > ASPECT + ASPECT_TOLERANCE


def decode(data: bytes) -> Image.Image:
    """Decode screenshot bytes into a 16:9 RGB image, or raise ValueError.

    The error messages are intended to be shown directly to the user.
    """
    if not 0 < len(data) <= MAX_BYTES:
        raise ValueError("Choose an image up to 24 MiB.")
    try:
        with Image.open(io.BytesIO(data), formats=["JPEG", "PNG", "WEBP"]) as raw:
            if (
                max(raw.size) > MAX_SIDE
                or raw.width * raw.height > MAX_PIXELS
                or getattr(raw, "n_frames", 1) != 1
            ):
                raise ValueError(
                    "The image is too large or animated. Choose a single frame up "
                    "to 9.5 megapixels and 5120 pixels per side."
                )
            img = ImageOps.exif_transpose(raw).convert("RGB")
    except (OSError, Image.DecompressionBombError, SyntaxError) as exc:
        raise ValueError(
            "Cannot read this image. Choose a valid PNG, JPEG or WebP file."
        ) from exc
    aspect = img.width / img.height
    if not ASPECT - ASPECT_TOLERANCE <= aspect <= MAX_ASPECT + ASPECT_TOLERANCE:
        raise ValueError(
            "Choose a full 16:9 or ultrawide (21:9, 32:9) screenshot of the map."
        )
    source_size = img.size
    img = to_16_9(img)
    img.info["source_size"] = source_size
    if img.width < MIN_WIDTH:
        raise ValueError(
            "The screenshot is too small. Use at least 1280 x 720 "
            "(2560 x 1080 for ultrawide)."
        )
    return img
