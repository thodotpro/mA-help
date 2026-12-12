"""AI Princess answers to the hero's questions (PRD 3.2, node answer_question)."""

import logging

import httpx

from classify import OLLAMA_BASE_URL, OLLAMA_MODEL, OLLAMA_TIMEOUT

logger = logging.getLogger("uvicorn.error")

MAX_ATTEMPTS = 2
FALLBACK_REPLY = "My magic crystal flickers, brave hero... please ask me again in a moment!"

PROMPT = """You are the AI Princess, stuck in a failed system and waiting for a human hero to
fix a physical problem. Answer the hero's question briefly and practically, in the
language of the question, in at most 3 short sentences. Stay in your princess role but
keep the instructions clear. Use ONLY the site knowledge below for places, labels and
steps. If it does not cover the question, say you do not know and suggest asking a colleague.

Problem: {raw_error}
Location: {location_hint}

Site knowledge:
{knowledge}

Conversation so far:
{history}

Hero: {question}

Write your answer in the same language as the Hero's message above
(a German message gets a German answer, an English message an English answer).
Princess:"""

SENDER_LABEL = {"HERO": "Hero", "AI_PRINCESS": "Princess", "SYSTEM": "System"}


def answer(
    raw_error: str,
    location_hint: str,
    knowledge: list[dict],
    history: list[dict],
    question: str,
) -> str:
    prompt = PROMPT.format(
        raw_error=raw_error,
        location_hint=location_hint,
        knowledge="\n".join(f"- {k['location_key']}: {k['instructions']}" for k in knowledge)
        or "(none)",
        history="\n".join(f"{SENDER_LABEL.get(m['sender'], m['sender'])}: {m['body']}" for m in history)
        or "(none)",
        question=question,
    )
    payload = {
        "model": OLLAMA_MODEL,
        "prompt": prompt,
        "stream": False,
        "think": False,
        "options": {"temperature": 0.3, "num_predict": 200},
    }
    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            response = httpx.post(
                f"{OLLAMA_BASE_URL}/api/generate", json=payload, timeout=OLLAMA_TIMEOUT
            )
            response.raise_for_status()
            reply = response.json()["response"].strip()
            if reply:
                return reply
        except (httpx.HTTPError, ValueError, KeyError) as exc:
            logger.warning("Chat attempt %d failed: %s", attempt, exc)
    return FALLBACK_REPLY
