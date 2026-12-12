"""LangGraph workflow for quests (PRD section 3)."""

import sqlite3
from typing import Annotated, Literal, Optional, TypedDict

from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import add_messages
from langgraph.graph.state import CompiledStateGraph

import db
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
    latest_photo_b64: Optional[str]

    # Verification & resolution
    photo_verified: bool
    external_verified: bool
    verification_feedback: Optional[str]
    status: Literal[
        "NEW", "ASSIGNED", "WAITING_FOR_HERO",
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
        latest_photo_b64=None,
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


def build_graph(conn: sqlite3.Connection) -> CompiledStateGraph:
    """Compile the workflow with checkpoints stored through ``conn``."""
    builder = StateGraph(QuestState)
    builder.add_node("ingest", ingest)
    builder.add_edge(START, "ingest")
    builder.add_node("classify_and_assign", classify_and_assign)
    builder.add_edge("ingest", "classify_and_assign")
    builder.add_edge("classify_and_assign", END)

    checkpointer = SqliteSaver(conn)
    checkpointer.setup()
    return builder.compile(checkpointer=checkpointer)
