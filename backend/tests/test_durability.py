"""Slice 2: the workflow pauses at await_hero_action and survives a restart."""

import json

from fastapi.testclient import TestClient
from langgraph.types import Command

import db
import main
from test_slice1 import ANSWER, ERROR, fake_ollama


def thread(quest_id: str) -> dict:
    return {"configurable": {"thread_id": quest_id}}


def test_pause_and_resume_after_restart(monkeypatch):
    fake_ollama(monkeypatch, json.dumps(ANSWER))

    with TestClient(main.app) as first:
        first.post("/v1/demo/reset")
        quest_id = first.post("/v1/quests", json=ERROR).json()["quest_id"]
        state = first.app.state.graph.get_state(thread(quest_id))
        assert state.next == ("await_hero_action",)
        assert state.values["status"] == "WAITING_FOR_HERO"

    # Leaving the block closes the connection; entering again builds a new graph
    # from the database file only, as after `docker compose restart backend`.
    with TestClient(main.app) as second:
        graph = second.app.state.graph
        restored = graph.get_state(thread(quest_id))
        assert restored.next == ("await_hero_action",)
        assert restored.values["raw_error"] == ERROR["raw_error"]
        assert restored.values["assigned_hero_id"] == "hero_alex"

        graph.invoke(Command(resume={"type": "claim", "hero_id": "hero_alex"}), thread(quest_id))
        resumed = graph.get_state(thread(quest_id))
        assert resumed.values["status"] == "IN_PROGRESS"
        assert resumed.next == ("await_hero_action",)
        assert db.get_quest(quest_id)["status"] == "IN_PROGRESS"
