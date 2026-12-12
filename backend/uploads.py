"""Storing proof photos on the data volume."""

import base64
import binascii
import os
from pathlib import Path

UPLOADS_DIR = Path(os.getenv("MAIHELP_UPLOADS_DIR", "/app/data/uploads"))
MAX_PHOTO_BYTES = 10 * 1024 * 1024

# Magic bytes -> file extension
SIGNATURES = {b"\xff\xd8\xff": "jpg", b"\x89PNG\r\n\x1a\n": "png"}


class InvalidPhoto(ValueError):
    pass


class PhotoTooLarge(InvalidPhoto):
    pass


def save_proof(quest_id: str, image_base64: str) -> Path:
    """Decode and store the photo as ``{quest_id}_proof.<ext>``; a retry overwrites it."""
    if image_base64.startswith("data:"):
        image_base64 = image_base64.partition(",")[2]
    # 4 base64 characters carry 3 bytes; check before decoding a huge string.
    if len(image_base64) > MAX_PHOTO_BYTES * 4 // 3 + 4:
        raise PhotoTooLarge("Photo is too large")
    try:
        data = base64.b64decode(image_base64, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise InvalidPhoto("Photo is not valid base64") from exc
    extension = next((ext for sig, ext in SIGNATURES.items() if data.startswith(sig)), None)
    if extension is None:
        raise InvalidPhoto("Photo must be a JPEG or PNG image")

    UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
    for old in UPLOADS_DIR.glob(f"{quest_id}_proof.*"):
        old.unlink()  # a retry may switch between JPEG and PNG
    path = UPLOADS_DIR / f"{quest_id}_proof.{extension}"
    path.write_bytes(data)
    return path
