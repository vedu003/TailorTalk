"""Proves that a file is a photo, and makes a clean new one from it."""

import io

from PIL import Image, ImageOps

from app.helpers.errors import AppError

KINDS = ["JPEG", "PNG", "WEBP"]
MAX_PIXELS = 25_000_000  # a small file can unpack into a picture that fills the memory
LONGEST_SIDE = 1600
QUALITY = 82


def clean_photo(content: bytes) -> bytes:
    """A new JPEG with only the picture itself. The place and phone that a camera writes into its
    files are left behind."""
    bad = AppError(422, "bad_photo", "This file is not a photo that can be used.")
    try:
        with Image.open(io.BytesIO(content), formats=KINDS) as photo:
            if photo.width * photo.height > MAX_PIXELS:  # known before anything is unpacked
                raise bad
            upright = ImageOps.exif_transpose(photo).convert("RGBA")
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError):
        raise bad from None
    upright.thumbnail((LONGEST_SIDE, LONGEST_SIDE))
    clean = Image.new("RGB", upright.size, "white")  # behind see-through parts
    clean.paste(upright, mask=upright)
    file = io.BytesIO()
    clean.save(file, "JPEG", quality=QUALITY, optimize=True)
    return file.getvalue()
