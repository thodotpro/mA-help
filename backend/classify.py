"""Quest classification with Ollama and deterministic hero routing (PRD 3.2, 3.3)."""

import logging
import os
from typing import Literal

import httpx
from pydantic import BaseModel, Field, ValidationError

OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://ollama:11434")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "gemma4:e2b")
OLLAMA_TIMEOUT = float(os.getenv("OLLAMA_TIMEOUT", "60"))
MAX_ATTEMPTS = 3  # first call plus 2 retries

logger = logging.getLogger("uvicorn.error")


Category = Literal["ELECTRICAL", "NETWORK", "SIGNATURE", "GENERAL"]


class Routing(BaseModel):
    """Step 1: just enough to pick a person. Short output, so the quest appears fast."""

    error_category: Category
    confidence: float = Field(ge=0, le=1)


class Description(BaseModel):
    """Step 2: the wording of the quest, filled in while the quest is already on the board."""

    quest_title: str = Field(max_length=60)
    princess_message: str = Field(max_length=240)
    verification_criteria: str = Field(max_length=160)


ROUTING_PROMPT = """Classify a physical-world fault (English or German). Reply with one JSON object:
{{"error_category": "ELECTRICAL|NETWORK|SIGNATURE|GENERAL", "confidence": <0-1>}}
ELECTRICAL: power, fuses, breakers (Sicherung, Strom). NETWORK: cables, switches, ports, connectivity.
SIGNATURE: wet-ink signatures (Unterschrift). GENERAL: anything else.
Fault: {raw_error}
"""

DESCRIPTION_PROMPT = """You write a short RPG-style quest for a physical fault (English or German).
Reply with one JSON object:
{{"quest_title": "<max 40 characters>",
 "princess_message": "<one dramatic sentence from an AI princess, max 100 characters>",
 "verification_criteria": "<the ONE thing a single proof photo must show once fixed, max 80 characters>"}}
verification_criteria must name one object and its fixed state, for example "Breaker switch in the ON position",
"Network cable plugged into the switch port" or "Handwritten signature on the invoice". Never ask for two things.
Source system: {source_system}
Location: {location_hint}
Fault: {raw_error}
"""

# The demo scenarios expect fixed rewards (PRD section 7), so the category decides.
BOUNTY_BY_CATEGORY = {"ELECTRICAL": 150, "NETWORK": 100, "SIGNATURE": 75, "GENERAL": 50}
SKILL_BY_CATEGORY = {
    "ELECTRICAL": "electrician",
    "NETWORK": "network_ops",
    "SIGNATURE": "authorized_signer",
    "GENERAL": "general",
}

FALLBACK_ROUTING = Routing(error_category="GENERAL", confidence=0.0)
FALLBACK_DESCRIPTION = Description(
    quest_title="A Mysterious Disturbance",
    princess_message="Hero, something is wrong in the realm and I cannot tell what!",
    verification_criteria="Photo shows that the reported problem has been fixed.",
)


def _ask(prompt: str, model: type[BaseModel], num_predict: int, fallback):
    """One JSON answer from the model, validated; the fallback if it keeps failing."""
    payload = {
        "model": OLLAMA_MODEL,
        "prompt": prompt,
        "format": "json",
        "stream": False,
        "think": False,
        "options": {"temperature": 0.2, "num_predict": num_predict},
    }
    for attempt in range(1, MAX_ATTEMPTS + 1):
        answer = ""
        try:
            response = httpx.post(
                f"{OLLAMA_BASE_URL}/api/generate", json=payload, timeout=OLLAMA_TIMEOUT
            )
            response.raise_for_status()
            answer = response.json()["response"]
            return model.model_validate_json(answer)
        except (httpx.HTTPError, ValidationError, ValueError, KeyError) as exc:
            logger.warning(
                "%s attempt %d failed: %s | answer: %.200s", model.__name__, attempt, exc, answer
            )
    return fallback


def warm_up() -> None:
    """Load the model into memory so the first real quest does not wait for it (about 15 s)."""
    try:
        httpx.post(
            f"{OLLAMA_BASE_URL}/api/generate",
            json={"model": OLLAMA_MODEL, "prompt": "Ready?", "stream": False, "think": False,
                  "options": {"num_predict": 1}},
            timeout=300,
        ).raise_for_status()
        logger.info("Model %s is loaded", OLLAMA_MODEL)
    except httpx.HTTPError as exc:
        logger.warning("Model warm-up failed: %r", exc)


def route(raw_error: str) -> Routing:
    """Step 1 (about 1 s on a CPU): category and confidence."""
    return _ask(ROUTING_PROMPT.format(raw_error=raw_error), Routing, 60, FALLBACK_ROUTING)


def describe(source_system: str, raw_error: str, location_hint: str) -> Description:
    """Step 2 (2-3 s on a CPU): title, princess message and photo criteria."""
    prompt = DESCRIPTION_PROMPT.format(
        source_system=source_system, location_hint=location_hint, raw_error=raw_error
    )
    return _ask(prompt, Description, 200, FALLBACK_DESCRIPTION)


MIN_CONFIDENCE = 0.6


def select_hero(required_skill: str, confidence: float, heroes: list[dict]) -> str | None:
    """Pick the available person with the required skill and the fewest active quests.

    There is deliberately no fallback to people without the skill: electrics, network and
    above all signatures need the right person. If nobody qualifies, or the AI is unsure what
    the problem is, None is returned and the quest is escalated to an admin.
    """
    if confidence < MIN_CONFIDENCE:
        return None
    candidates = [h for h in heroes if h["is_available"] and required_skill in h["skills"]]
    if not candidates:
        return None
    return min(candidates, key=lambda h: (h["active_quests"], h["id"]))["id"]


def escalation_reason(required_skill: str, confidence: float) -> str:
    """Why select_hero found nobody, in words an admin can act on."""
    if confidence < MIN_CONFIDENCE:
        return "The AI is not sure what the problem is. Please check it and pick the right person."
    return f"Nobody with the skill '{required_skill}' is available right now."
