"""Photo verification with the local vision model (PRD 3.2 verify_fix, 3.3 schema 2)."""

import base64
import io
import logging
import os
from pathlib import Path

import httpx
from PIL import Image, ImageOps, ImageStat, UnidentifiedImageError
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


class Judgement(BaseModel):
    """What the text-only judge returns; combined with the description into a Verdict."""

    passed: bool
    princess_reply: str = Field(max_length=200)


# Step 1 sees only the image. When the model also knew what the photo should show, it
# "saw" it in blank, black and noise images and approved everything.
DESCRIBE_PROMPT = """Describe in two or three short sentences what is visible in this photo.
Name the main objects and their state: for example a switch up or down and what its label says,
a light on or off, a cable plugged in or not. Also say whether there is any handwriting, ink or
signature, and quote readable labels.
If the image is blank, uniformly colored, very dark or blurry, or has no clear subject, say exactly that.
Do not guess and do not mention anything you cannot see."""

# Step 2 is text only: it compares that description with what was required.
JUDGE_PROMPT = """You check proof photos for an AI Princess whose system is blocked by a physical problem.
A human hero took a photo to show the problem is fixed. You cannot see the photo, but
someone described it without knowing the task.

Problem: {raw_error}
The photo must show: {criteria}
Description of the photo: {description}

Rules:
- passed is true if the description plausibly matches the main thing that is required. Do not
  insist on every detail, exact wording or perfect quality; if the criteria name two things and
  the description matches the first and does not contradict the second, it still passes. For
  example "handwriting in ink on paper" matches a required hand-written signature on a document.
- A description of a blank, dark, blurry or unrelated image, or one that shows the problem
  still present, means passed is false.
- princess_reply: one or two short sentences in the voice of a playful AI princess. Speak as
  if you saw the photo yourself and never mention a "description". If it failed, say
  specifically what is missing or wrong. If it passed, thank the hero.
  Write it in the same language as the Problem text.

Reply with exactly one flat JSON object with these keys and nothing else:
{{"passed": <true|false>, "princess_reply": "<text>"}}
"""

BLANK = Verdict(
    passed=False,
    observed_details="The photo is blank or a single flat color.",
    princess_reply="Oh dear, that photo is completely blank! Show me the real thing, brave hero.",
)

UNREADABLE = Verdict(
    passed=False,
    observed_details="The photo could not be analysed.",
    princess_reply="My crystal ball is cloudy, hero... please send a clearer photo!",
)


BLANK_STDDEV = 4.0  # grey-level spread below this means a flat, empty picture


def prepare_photo(photo_path: str) -> tuple[str, bool]:
    """Base64 JPEG for the model (upright, at most VISION_MAX_WIDTH wide) and a blank flag."""
    data = Path(photo_path).read_bytes()
    try:
        with Image.open(io.BytesIO(data)) as source:
            image = ImageOps.exif_transpose(source).convert("RGB")
    except (UnidentifiedImageError, OSError):
        return base64.b64encode(data).decode(), False  # let the model decide
    blank = ImageStat.Stat(image.convert("L")).stddev[0] < BLANK_STDDEV
    if image.width > VISION_MAX_WIDTH:
        image = image.resize((VISION_MAX_WIDTH, round(image.height * VISION_MAX_WIDTH / image.width)))
    buffer = io.BytesIO()
    image.save(buffer, format="JPEG", quality=85)
    return base64.b64encode(buffer.getvalue()).decode(), blank


def ask(prompt: str, images: list[str] | None = None, as_json: bool = False) -> str:
    """One Ollama call with a few attempts; returns the raw answer text."""
    payload: dict = {
        "model": OLLAMA_MODEL,
        "prompt": prompt,
        "stream": False,
        "think": False,
        "options": {"temperature": 0.1, "num_predict": 300},
    }
    if images:
        payload["images"] = images
    if as_json:
        payload["format"] = "json"
    response = httpx.post(f"{OLLAMA_BASE_URL}/api/generate", json=payload, timeout=OLLAMA_TIMEOUT)
    response.raise_for_status()
    return response.json()["response"].strip()


def check_photo(raw_error: str, criteria: str, photo_path: str) -> Verdict:
    """Judge the photo in two steps; if the model never answers properly it does not pass."""
    image, blank = prepare_photo(photo_path)
    if blank:
        return BLANK

    description = ""
    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            description = ask(DESCRIBE_PROMPT, images=[image])[:300]
            if description:
                break
        except (httpx.HTTPError, ValueError, KeyError) as exc:
            logger.warning("Photo description attempt %d failed: %s", attempt, exc)
    if not description:
        return UNREADABLE

    prompt = JUDGE_PROMPT.format(raw_error=raw_error, criteria=criteria, description=description)
    for attempt in range(1, MAX_ATTEMPTS + 1):
        answer = ""
        try:
            answer = ask(prompt, as_json=True)
            judged = Judgement.model_validate_json(answer)
            return Verdict(
                passed=judged.passed,
                observed_details=description[:160],
                princess_reply=judged.princess_reply,
            )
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
