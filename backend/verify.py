"""Photo verification with the local vision model (PRD 3.2 verify_fix, 3.3 schema 2)."""

import base64
import io
import logging
import os
from pathlib import Path

import httpx
from PIL import Image, ImageOps, UnidentifiedImageError
from pydantic import BaseModel, Field, ValidationError

from classify import OLLAMA_BASE_URL, OLLAMA_MODEL, OLLAMA_TIMEOUT, MAX_ATTEMPTS

logger = logging.getLogger("uvicorn.error")

CALLBACK_TIMEOUT = 5.0
# Vision cost grows with image size; on a CPU 512 px is about 3x faster than 1024 px.
VISION_MAX_WIDTH = int(os.getenv("MAIHELP_VISION_MAX_WIDTH", "512"))


class Verdict(BaseModel):
    """PRD section 3.3, schema 2."""

    passed: bool
    observed_details: str = Field(max_length=160)
    princess_reply: str = Field(max_length=200)


PROMPT = """You check proof photos for an AI Princess whose system is blocked by a physical problem.
A human hero took the photo to show the problem is fixed. Judge ONLY what you can see.

Problem: {raw_error}
The photo must show: {criteria}

Rules:
- passed is true only if the photo clearly shows what is required above.
- A blank, dark, blurry or unrelated image, or one that shows the problem still present, fails.
- Do not ask for perfection: if the photo plausibly shows what is required, it passes.
- observed_details: what you actually see, at most 120 characters.
- princess_reply: one or two short sentences in the voice of a playful AI princess. If it
  failed, say specifically what is missing or wrong. If it passed, thank the hero.
  Write it in the same language as the Problem text.

Reply with exactly one flat JSON object with these keys, in this order, and nothing else.
First describe what you see, then decide:
{{"observed_details": "<text>", "passed": <true|false>, "princess_reply": "<text>"}}
"""

UNREADABLE = Verdict(
    passed=False,
    observed_details="The photo could not be analysed.",
    princess_reply="My crystal ball is cloudy, hero... please send a clearer photo!",
)


def encode_photo(photo_path: str) -> str:
    """Base64 JPEG for the model: upright and no wider than VISION_MAX_WIDTH."""
    data = Path(photo_path).read_bytes()
    try:
        with Image.open(io.BytesIO(data)) as source:
            image = ImageOps.exif_transpose(source).convert("RGB")
    except (UnidentifiedImageError, OSError):
        return base64.b64encode(data).decode()  # let the model decide
    if image.width > VISION_MAX_WIDTH:
        image = image.resize((VISION_MAX_WIDTH, round(image.height * VISION_MAX_WIDTH / image.width)))
    buffer = io.BytesIO()
    image.save(buffer, format="JPEG", quality=85)
    return base64.b64encode(buffer.getvalue()).decode()


def check_photo(raw_error: str, criteria: str, photo_path: str) -> Verdict:
    """Ask the vision model; if it never gives a valid answer the photo does not count."""
    image = encode_photo(photo_path)
    payload = {
        "model": OLLAMA_MODEL,
        "prompt": PROMPT.format(raw_error=raw_error, criteria=criteria),
        "images": [image],
        "format": "json",
        "stream": False,
        "think": False,
        "options": {"temperature": 0.1, "num_predict": 300},
    }
    for attempt in range(1, MAX_ATTEMPTS + 1):
        answer = ""
        try:
            response = httpx.post(
                f"{OLLAMA_BASE_URL}/api/generate", json=payload, timeout=OLLAMA_TIMEOUT
            )
            response.raise_for_status()
            answer = response.json()["response"]
            return Verdict.model_validate_json(answer)
        except (httpx.HTTPError, ValidationError, ValueError, KeyError) as exc:
            logger.warning("Verification attempt %d failed: %s | answer: %.200s", attempt, exc, answer)
    return UNREADABLE


def external_check(callback_url: str | None) -> bool:
    """Ask the reporting system whether it is healthy again (the hardware check).

    Without a callback URL there is nothing to check. Otherwise a 2xx answer counts;
    if the body is JSON with a ``healthy`` field, that must be true.
    """
    if not callback_url:
        return True
    try:
        response = httpx.get(callback_url, timeout=CALLBACK_TIMEOUT)
        if not response.is_success:
            return False
        try:
            body = response.json()
        except ValueError:
            return True
        return not isinstance(body, dict) or body.get("healthy", True) is True
    except httpx.HTTPError as exc:
        logger.warning("Callback %s failed: %s", callback_url, exc)
        return False


EXTERNAL_FAILED_REPLY = (
    "The photo looks good, hero, but my systems still report the problem. "
    "Please check again and send a new photo!"
)
