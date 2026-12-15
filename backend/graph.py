"""LangGraph workflow for quests (PRD section 3)."""

import sqlite3
from typing import Annotated, Literal, Optional, TypedDict

from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import add_messages
from langgraph.graph.state import CompiledStateGraph
from langgraph.types import interrupt

import db
from chat import answer
from classify import (
    BOUNTY_BY_CATEGORY,
    SKILL_BY_CATEGORY,
    describe,
    escalation_reason,
    route,
    select_hero,
)
from verify import EXTERNAL_FAILED_REPLY, check_photo, external_check


class QuestState(TypedDict):
    quest_id: str
    raw_error: str
    source_system: str
    location_hint: str
    callback_url: Optional[str]

    # Classification & assignment
    error_category: Optional[str]
    required_skill: Optional[str]
    assigned_hero_id: Optional[str]
    quest_title: Optional[str]
    princess_message: Optional[str]
    verification_criteria: Optional[str]
    bounty_points: int
    routing_confidence: float
    escalation_reason: Optional[str]

    # Interactive loop (chat & photo)
    chat_history: Annotated[list[dict], add_messages]
    pending_action: Optional[dict]
    latest_photo_path: Optional[str]  # file on the data volume, never the image itself

    # Verification & resolution
    photo_verified: bool
    external_verified: bool
    verification_feedback: Optional[str]
    status: Literal[
        "NEW", "ASSIGNED", "WAITING_FOR_HERO", "IN_PROGRESS",
        "VERIFYING", "RESOLVED", "NEEDS_RETRY", "ESCALATED",
    ]


def initial_state(
    quest_id: str,
    source_system: str,
    raw_error: str,
    location_hint: str,
    callback_url: Optional[str],
) -> QuestState:
    return QuestState(
        quest_id=quest_id,
        raw_error=raw_error,
        source_system=source_system,
        location_hint=location_hint,
        callback_url=callback_url,
        error_category=None,
        required_skill=None,
        assigned_hero_id=None,
        quest_title=None,
        princess_message=None,
        verification_criteria=None,
        bounty_points=50,
        routing_confidence=0.0,
        escalation_reason=None,
        chat_history=[],
        pending_action=None,
        latest_photo_path=None,
        photo_verified=False,
        external_verified=False,
        verification_feedback=None,
        status="NEW",
    )


def ingest(state: QuestState) -> dict:
    """Write the new quest to the read-model table."""
    db.insert_quest(state)
    return {}


def classify_and_assign(state: QuestState) -> dict:
    """Step 1: category, person and bounty. The quest is on the board as soon as this returns."""
    result = route(state["raw_error"])
    skill = SKILL_BY_CATEGORY[result.error_category]
    update = {
        "error_category": result.error_category,
        "required_skill": skill,
        "routing_confidence": result.confidence,
        "bounty_points": BOUNTY_BY_CATEGORY[result.error_category],
        "assigned_hero_id": select_hero(skill, result.confidence, db.heroes_with_load()),
        # Written by describe_quest a moment later.
        "quest_title": None,
        "princess_message": None,
        "verification_criteria": None,
    }
    if update["assigned_hero_id"]:
        update["status"] = "WAITING_FOR_HERO"
        update["escalation_reason"] = None
    else:
        # Nobody qualified: an admin decides (see /v1/admin/quests/{id}/assign).
        update["status"] = "ESCALATED"
        update["escalation_reason"] = escalation_reason(skill, result.confidence)
    db.assign_quest(state["quest_id"], update)
    if update["status"] == "ESCALATED":
        db.audit("system", "quest_escalated", state["quest_id"], {"reason": update["escalation_reason"]})
    return update


def describe_quest(state: QuestState) -> dict:
    """Step 2: wording of the quest. Until it is saved the quest cannot be accepted."""
    text = describe(state["source_system"], state["raw_error"], state["location_hint"])
    update = text.model_dump()
    db.set_quest_text(state["quest_id"], update)
    return update


def await_hero_action(state: QuestState) -> dict:
    """Pause until the hero acts; the API resumes the thread with a payload."""
    payload = interrupt({"quest_id": state["quest_id"], "status": state["status"]})
    update: dict = {"pending_action": payload}
    if payload.get("type") == "claim":
        # Side effects go after interrupt(): the node runs again from the top on resume.
        db.set_quest_status(state["quest_id"], "IN_PROGRESS")
        update["status"] = "IN_PROGRESS"
    elif payload.get("type") == "photo":
        path = payload["path"]
        db.set_proof_photo(state["quest_id"], path)
        db.add_message(state["quest_id"], "HERO", payload.get("note") or "Proof photo", path)
        update["latest_photo_path"] = path
    return update


def answer_question(state: QuestState) -> dict:
    """Answer the hero's question from the site knowledge, then wait again."""
    question = state["pending_action"]["text"]
    quest_id = state["quest_id"]
    reply = answer(
        raw_error=state["raw_error"],
        location_hint=state["location_hint"],
        knowledge=db.relevant_knowledge(state["error_category"], state["location_hint"]),
        history=db.get_messages(quest_id),
        question=question,
    )
    db.add_message(quest_id, "HERO", question)
    db.add_message(quest_id, "AI_PRINCESS", reply)
    return {
        "chat_history": [
            {"role": "user", "content": question},
            {"role": "assistant", "content": reply},
        ]
    }


def verify_fix(state: QuestState) -> dict:
    """Check the proof photo with the vision model and, if set, the callback URL."""
    quest_id = state["quest_id"]
    db.set_quest_status(quest_id, "VERIFYING")
    verdict = check_photo(
        state["raw_error"], state["verification_criteria"] or state["raw_error"],
        state["latest_photo_path"],
    )
    external_ok = external_check(state["callback_url"]) if verdict.passed else False
    update: dict = {
        "photo_verified": verdict.passed,
        "external_verified": external_ok,
        "verification_feedback": verdict.observed_details,
    }
    reply = EXTERNAL_FAILED_REPLY if verdict.passed and not external_ok else verdict.princess_reply
    db.add_message(quest_id, "AI_PRINCESS", reply)
    update["chat_history"] = [{"role": "assistant", "content": reply}]
    if not (verdict.passed and external_ok):
        db.set_quest_status(quest_id, "NEEDS_RETRY")
        update["status"] = "NEEDS_RETRY"
    return update


def award_points(state: QuestState) -> dict:
    """Credit the bounty to the hero's ledger and close the quest."""
    points = state["bounty_points"]
    hero_id = state["assigned_hero_id"]
    hero = db.get_user(hero_id)
    db.award_points(
        state["quest_id"],
        hero_id,
        points,
        reason=f"Quest resolved: {state['quest_title'] or state['raw_error']}",
        message=f"Victory! The realm is saved. +{points} Bonuspunkte for {hero['display_name']}!",
    )
    return {"status": "RESOLVED"}


def route_after_hero_action(state: QuestState) -> str:
    action = (state["pending_action"] or {}).get("type")
    return {"question": "answer_question", "photo": "verify_fix"}.get(action, "await_hero_action")


def route_after_verify(state: QuestState) -> str:
    if state["photo_verified"] and state["external_verified"]:
        return "award_points"
    return "await_hero_action"


def build_graph(conn: sqlite3.Connection) -> CompiledStateGraph:
    """Compile the workflow with checkpoints stored through ``conn``."""
    builder = StateGraph(QuestState)
    builder.add_node("ingest", ingest)
    builder.add_edge(START, "ingest")
    builder.add_node("classify_and_assign", classify_and_assign)
    builder.add_edge("ingest", "classify_and_assign")
    builder.add_node("describe_quest", describe_quest)
    builder.add_edge("classify_and_assign", "describe_quest")
    builder.add_node("await_hero_action", await_hero_action)
    builder.add_edge("describe_quest", "await_hero_action")
    builder.add_node("answer_question", answer_question)
    builder.add_node("verify_fix", verify_fix)
    builder.add_node("award_points", award_points)
    builder.add_conditional_edges(
        "await_hero_action",
        route_after_hero_action,
        ["answer_question", "verify_fix", "await_hero_action"],
    )
    builder.add_edge("answer_question", "await_hero_action")
    builder.add_conditional_edges(
        "verify_fix", route_after_verify, ["award_points", "await_hero_action"]
    )
    builder.add_edge("award_points", END)

    checkpointer = SqliteSaver(conn)
    checkpointer.setup()
    return builder.compile(checkpointer=checkpointer)
