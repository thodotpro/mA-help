"""Slice 1: ingest -> classify_and_assign -> SQLite.

Run with: docker compose exec backend python -m pytest
The live test is skipped when Ollama or the model is not available.
"""

import json

import httpx
import pytest
from fastapi.testclient import TestClient

import classify
import db
import main

ERROR = {
    "source_system": "Test-Monitor",
    "raw_error": "Sicherung im Serverraum B ausgefallen",
    "location_hint": "Serverraum B",
}

ANSWER = {
    "error_category": "ELECTRICAL",
    "required_skill": "electrician",
    "bounty_points": 150,
    "quest_title": "The Silent Server Room",
    "princess_message": "Hero, my lights have gone out!",
    "verification_criteria": "Breaker is in the ON position.",
    "confidence": 0.95,
}


@pytest.fixture
def client():
    with TestClient(main.app) as c:
        c.post("/v1/demo/reset")
        yield c


def fake_ollama(monkeypatch, *replies: str) -> list:
    """Replace the Ollama call; return the list of recorded calls."""
    calls = []

    def post(url, **kwargs):
        calls.append(kwargs["json"])
        reply = replies[min(len(calls), len(replies)) - 1]
        return httpx.Response(200, json={"response": reply}, request=httpx.Request("POST", url))

    monkeypatch.setattr(classify.httpx, "post", post)
    return calls


def node_transitions(client, quest_id: str) -> list[str]:
    config = {"configurable": {"thread_id": quest_id}}
    history = list(client.app.state.graph.get_state_history(config))
    # History is newest first; "next" names the node that ran after a checkpoint.
    return [node for snapshot in reversed(history) for node in snapshot.next]


def check_pipeline(client, status: str = "WAITING_FOR_HERO") -> dict:
    response = client.post("/v1/quests", json=ERROR)
    assert response.status_code == 201
    quest_id = response.json()["quest_id"]

    record = db.get_quest(quest_id)
    assert record["raw_error"] == ERROR["raw_error"]
    assert record["status"] == status
    assert node_transitions(client, quest_id) == [
        "__start__", "ingest", "classify_and_assign", "describe_quest", "await_hero_action",
    ]
    return record


def test_pipeline(client, monkeypatch):
    fake_ollama(monkeypatch, json.dumps(ANSWER))
    record = check_pipeline(client)
    assert record["error_category"] == "ELECTRICAL"
    assert record["assigned_hero_id"] == "hero_alex"
    assert record["bounty_points"] == 150


def test_retries_invalid_answer(client, monkeypatch):
    calls = fake_ollama(monkeypatch, "not json", "{}", json.dumps(ANSWER))
    assert check_pipeline(client)["assigned_hero_id"] == "hero_alex"
    assert len(calls) == 4  # three tries to route, one to describe


def test_falls_back_after_two_retries(client, monkeypatch):
    calls = fake_ollama(monkeypatch, "not json")
    # The AI could not classify: nobody is picked at random, an admin decides.
    record = check_pipeline(client, status="ESCALATED")
    assert record["error_category"] == "GENERAL"
    assert record["assigned_hero_id"] is None
    assert len(calls) == 6  # three tries to route, three to describe


@pytest.mark.parametrize(
    ("category", "points"), [("ELECTRICAL", 150), ("NETWORK", 100), ("SIGNATURE", 75), ("GENERAL", 50)]
)
def test_bounty_follows_the_category(client, monkeypatch, category, points):
    # The model suggests 250 every time; the category decides.
    answer = {**ANSWER, "error_category": category, "bounty_points": 250}
    fake_ollama(monkeypatch, json.dumps(answer))
    quest = client.post("/v1/quests", json=ERROR).json()
    assert quest["bounty_points"] == points


def hero(hero_id, skills, load, available=True):
    return {"id": hero_id, "skills": skills, "active_quests": load, "is_available": available}


def test_select_hero():
    heroes = [
        hero("a", ["electrician", "general"], 2),
        hero("b", ["electrician", "general"], 1),
        hero("c", ["general"], 0),
        hero("d", ["electrician"], 0, available=False),
    ]
    assert classify.select_hero("electrician", 0.9, heroes) == "b"
    # No fallback to people without the skill: unsure AI or no specialist means escalation.
    assert classify.select_hero("electrician", 0.5, heroes) is None
    assert classify.select_hero("network_ops", 0.9, heroes) is None
    assert classify.select_hero("general", 0.9, heroes) == "c"
    assert classify.select_hero("general", 0.9, []) is None
    signer = hero("s", ["authorized_signer", "general"], 0)
    away = hero("s", ["authorized_signer", "general"], 0, available=False)
    assert classify.select_hero("authorized_signer", 0.9, heroes) is None
    assert classify.select_hero("authorized_signer", 0.9, heroes + [away]) is None
    assert classify.select_hero("authorized_signer", 0.9, heroes + [signer]) == "s"


def model_available() -> bool:
    try:
        tags = httpx.get(f"{classify.OLLAMA_BASE_URL}/api/tags", timeout=2).json()
    except (httpx.HTTPError, ValueError):
        return False
    return any(m["name"] == classify.OLLAMA_MODEL for m in tags.get("models", []))


@pytest.mark.skipif(not model_available(), reason="Ollama model not available")
def test_live_model(client):
    record = check_pipeline(client)
    assert record["error_category"] == "ELECTRICAL"
    assert record["assigned_hero_id"] == "hero_alex"


def test_quest_is_routed_before_it_is_described(client, monkeypatch):
    """The slow wording step must not delay the moment a person sees the quest (issue 34)."""
    seen = {}
    calls = []

    def post(url, **kwargs):
        calls.append(kwargs["json"]["prompt"])
        if len(calls) == 2:  # the describe call: the quest is already on the board
            quest = db.list_quests()[0]
            seen.update(quest)
            seen["prepared"] = main.is_prepared(client.app.state.graph, quest["id"])
        reply = json.dumps(ANSWER)
        return httpx.Response(200, json={"response": reply}, request=httpx.Request("POST", url))

    monkeypatch.setattr(classify.httpx, "post", post)
    quest_id = client.post("/v1/quests", json=ERROR).json()["quest_id"]
    assert seen["id"] == quest_id
    assert seen["assigned_hero_id"] == "hero_alex" and seen["status"] == "WAITING_FOR_HERO"
    assert seen["quest_title"] is None and seen["prepared"] is False  # text still missing, not acceptable yet
    final = db.get_quest(quest_id)
    assert final["quest_title"] == ANSWER["quest_title"]
    assert "Fault:" in calls[0] and "Location" not in calls[0]  # the routing prompt stays short
