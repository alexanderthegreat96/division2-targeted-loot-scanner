"""Decoding and validation of uploaded screenshots.

A screenshot must be a single-frame 16:9 image, at least 1280x720 and no
larger than 9.5 megapixels / 4096 px per side. These limits mirror the
in-game full-map view the scanner is calibrated against; anything else is
rejected early with a user-facing message.
"""

import io

from PIL import Image, ImageOps

MAX_BYTES = 24 * 1024 * 1024  # 24 MiB
MAX_SIDE = 4096
MAX_PIXELS = 9_500_000
MIN_WIDTH = 1280
ASPECT_TOLERANCE = 0.01  # how far from 16:9 we still accept


def decode(data: bytes) -> Image.Image:
    """Decode screenshot bytes into an RGB image, or raise ValueError.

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
                    "to 9.5 megapixels and 4096 pixels per side."
                )
            img = ImageOps.exif_transpose(raw).convert("RGB")
    except (OSError, Image.DecompressionBombError, SyntaxError) as exc:
        raise ValueError(
            "Cannot read this image. Choose a valid PNG, JPEG or WebP file."
        ) from exc
    if img.width < MIN_WIDTH or abs(img.width / img.height - 16 / 9) > ASPECT_TOLERANCE:
        raise ValueError(
            "Choose a full 16:9 screenshot at least 1280 x 720 pixels in size."
        )
    return img
