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


class Classification(BaseModel):
    """PRD section 3.3, schema 1."""

    error_category: Literal["ELECTRICAL", "NETWORK", "SIGNATURE", "GENERAL"]
    required_skill: Literal["electrician", "network_ops", "authorized_signer", "general"]
    bounty_points: int = Field(ge=25, le=250)
    quest_title: str = Field(max_length=60)
    princess_message: str = Field(max_length=240)
    verification_criteria: str = Field(max_length=160)
    confidence: float = Field(ge=0, le=1)


PROMPT = """You route physical-world faults to staff. Messages may be in English or German.

Categories and skills:
- ELECTRICAL / electrician: power, fuses, breakers (German: Sicherung, Strom)
- NETWORK / network_ops: cables, switches, ports, connectivity
- SIGNATURE / authorized_signer: wet-ink signatures (German: Unterschrift)
- GENERAL / general: anything else

Reply with exactly one flat JSON object with these keys and nothing else:
{{"error_category": "<ELECTRICAL|NETWORK|SIGNATURE|GENERAL>",
 "required_skill": "<electrician|network_ops|authorized_signer|general>",
 "bounty_points": <integer 25-250>,
 "quest_title": "<text>",
 "princess_message": "<text>",
 "verification_criteria": "<text>",
 "confidence": <number 0-1>}}

quest_title: short RPG quest name, at most 40 characters.
princess_message: one short dramatic sentence from an AI princess, at most 100 characters.
verification_criteria: what a proof photo must show, at most 80 characters.
bounty_points: 25 to 250 depending on urgency.
confidence: how sure you are about the category, 0 to 1.

Source system: {source_system}
Location: {location_hint}
Error: {raw_error}
"""

# The demo scenarios expect fixed rewards (PRD section 7). The model also suggests a
# value, but it picked 150 for everything, so the category decides.
BOUNTY_BY_CATEGORY = {"ELECTRICAL": 150, "NETWORK": 100, "SIGNATURE": 75, "GENERAL": 50}

FALLBACK = Classification(
    error_category="GENERAL",
    required_skill="general",
    bounty_points=50,
    quest_title="A Mysterious Disturbance",
    princess_message="Hero, something is wrong in the realm and I cannot tell what!",
    verification_criteria="Photo shows that the reported problem has been fixed.",
    confidence=0.0,
)


def classify(source_system: str, raw_error: str, location_hint: str) -> Classification:
    """Ask the model; fall back to a general quest so no incident gets lost."""
    prompt = PROMPT.format(
        source_system=source_system,
        location_hint=location_hint,
        raw_error=raw_error,
    )
    payload = {
        "model": OLLAMA_MODEL,
        "prompt": prompt,
        "format": "json",
        "stream": False,
        "think": False,
        "options": {"temperature": 0.2, "num_predict": 300},
    }
    for attempt in range(1, MAX_ATTEMPTS + 1):
        answer = ""
        try:
            response = httpx.post(
                f"{OLLAMA_BASE_URL}/api/generate", json=payload, timeout=OLLAMA_TIMEOUT
            )
            response.raise_for_status()
            answer = response.json()["response"]
            return Classification.model_validate_json(answer)
        except (httpx.HTTPError, ValidationError, ValueError, KeyError) as exc:
            logger.warning(
                "Classification attempt %d failed: %s | answer: %.200s", attempt, exc, answer
            )
    return FALLBACK


MIN_CONFIDENCE = 0.6
SKILL_BY_CATEGORY = {
    "ELECTRICAL": "electrician",
    "NETWORK": "network_ops",
    "SIGNATURE": "authorized_signer",
    "GENERAL": "general",
}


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
