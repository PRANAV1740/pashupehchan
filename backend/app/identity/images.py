"""Safe image intake for nose photos.

Every uploaded photo goes through here before any processing:
  * content type must be JPEG / PNG / WebP;
  * size is capped (read at most ``max_upload_bytes + 1`` bytes);
  * the image must actually decode, must not be a decompression bomb, and must
    not be tiny.
Anything else is a 422 with a machine-readable reason, never a 500.
"""
from __future__ import annotations

import io
import warnings

from fastapi import HTTPException, UploadFile
from PIL import Image, UnidentifiedImageError

from ..config import get_settings

ALLOWED_TYPES = {"image/jpeg", "image/png", "image/webp"}
ALLOWED_FORMATS = {"JPEG", "PNG", "WEBP", "MPO"}  # MPO = multi-picture JPEG from some phones


class ImageRejected(HTTPException):
    def __init__(self, reason: str):
        super().__init__(422, f"invalid_image:{reason}")


def _configure_pillow() -> None:
    Image.MAX_IMAGE_PIXELS = get_settings().max_image_pixels


def validate_bytes(data: bytes) -> None:
    s = get_settings()
    if not data:
        raise ImageRejected("empty")
    if len(data) > s.max_upload_bytes:
        raise ImageRejected("too_large")
    _configure_pillow()
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(io.BytesIO(data)) as img:
                fmt = img.format
                w, h = img.size
                img.verify()  # structural check without full decode
    except (Image.DecompressionBombError, Image.DecompressionBombWarning):
        raise ImageRejected("too_many_pixels") from None
    except (UnidentifiedImageError, OSError, SyntaxError, ValueError):
        raise ImageRejected("not_an_image") from None
    if fmt not in ALLOWED_FORMATS:
        raise ImageRejected("unsupported_format")
    if min(w, h) < s.min_image_side:
        raise ImageRejected("too_small")


async def read_upload(upload: UploadFile) -> bytes:
    s = get_settings()
    ctype = (upload.content_type or "").split(";")[0].strip().lower()
    if ctype not in ALLOWED_TYPES:
        raise ImageRejected("unsupported_type")
    data = await upload.read(s.max_upload_bytes + 1)
    validate_bytes(data)
    return data
