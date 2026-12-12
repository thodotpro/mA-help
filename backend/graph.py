"""LangGraph workflow for quests (PRD section 3)."""

import sqlite3
from typing import Annotated, Literal, Optional, TypedDict

from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph import START, StateGraph
from langgraph.graph.message import add_messages
from langgraph.graph.state import CompiledStateGraph
from langgraph.types import interrupt

import db
from chat import answer
from classify import classify, select_hero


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
    result = classify(state["source_system"], state["raw_error"], state["location_hint"])
    update = result.model_dump(exclude={"confidence"})
    update["routing_confidence"] = result.confidence
    update["assigned_hero_id"] = select_hero(
        result.required_skill, result.confidence, db.heroes_with_load()
    )
    update["status"] = "WAITING_FOR_HERO"
    db.assign_quest(state["quest_id"], update)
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
        db.add_message(state["quest_id"], "HERO", payload.get("note") or "📷 Proof photo", path)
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


def route_after_hero_action(state: QuestState) -> str:
    if (state["pending_action"] or {}).get("type") == "question":
        return "answer_question"
    return "await_hero_action"


def build_graph(conn: sqlite3.Connection) -> CompiledStateGraph:
    """Compile the workflow with checkpoints stored through ``conn``."""
    builder = StateGraph(QuestState)
    builder.add_node("ingest", ingest)
    builder.add_edge(START, "ingest")
    builder.add_node("classify_and_assign", classify_and_assign)
    builder.add_edge("ingest", "classify_and_assign")
    builder.add_node("await_hero_action", await_hero_action)
    builder.add_edge("classify_and_assign", "await_hero_action")
    builder.add_node("answer_question", answer_question)
    # Photos get their own route in a later issue; other actions go back to waiting.
    builder.add_conditional_edges(
        "await_hero_action", route_after_hero_action, ["answer_question", "await_hero_action"]
    )
    builder.add_edge("answer_question", "await_hero_action")

    checkpointer = SqliteSaver(conn)
    checkpointer.setup()
    return builder.compile(checkpointer=checkpointer)
