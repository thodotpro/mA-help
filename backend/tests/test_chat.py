"""Slice 3: chat with the AI Princess."""

import json

import httpx
import pytest
from fastapi.testclient import TestClient

import chat
import db
import main
from test_slice1 import ANSWER, ERROR, model_available
from test_slice1 import fake_ollama as fake_replies


@pytest.fixture
def client():
    with TestClient(main.app) as c:
        c.post("/v1/demo/reset")
        yield c


def hero(hero_id="hero_alex") -> dict:
    return {"X-Hero-Id": hero_id}


def test_question_is_answered_from_site_knowledge(client, monkeypatch):
    calls = fake_replies(monkeypatch, json.dumps(ANSWER), "Der Schaltschrank ist Panel C.")
    quest_id = client.post("/v1/quests", json=ERROR).json()["quest_id"]

    response = client.post(
        f"/v1/quests/{quest_id}/chat",
        json={"message": "Wo finde ich den Schaltschrank?"},
        headers=hero(),
    )
    assert response.status_code == 200
    assert [(m["sender"], m["body"]) for m in response.json()["messages"]] == [
        ("HERO", "Wo finde ich den Schaltschrank?"),
        ("AI_PRINCESS", "Der Schaltschrank ist Panel C."),
    ]
    prompt = calls[-1]["prompt"]
    assert "Panel C" in prompt and "Wo finde ich den Schaltschrank?" in prompt
    assert "Server Room 2B" not in prompt  # other categories stay out

    # Back at the pause point, status unchanged, and the next question sees the history.
    state = client.app.state.graph.get_state({"configurable": {"thread_id": quest_id}})
    assert state.next == ("await_hero_action",)
    assert state.values["status"] == "WAITING_FOR_HERO"
    fake_replies(monkeypatch, "Zweite Antwort.")
    client.post(f"/v1/quests/{quest_id}/chat", json={"message": "Und dann?"}, headers=hero())
    assert len(db.get_messages(quest_id)) == 4


def test_chat_checks(client, monkeypatch):
    fake_replies(monkeypatch, json.dumps(ANSWER))
    quest_id = client.post("/v1/quests", json=ERROR).json()["quest_id"]
    url, body = f"/v1/quests/{quest_id}/chat", {"message": "Hi"}
    assert client.post(url, json=body).status_code == 400
    assert client.post(url, json=body, headers=hero("hero_elena")).status_code == 403
    assert client.post("/v1/quests/missing/chat", json=body, headers=hero()).status_code == 404
    assert client.post(url, json={"message": ""}, headers=hero()).status_code == 422


def test_fallback_when_model_is_down(client, monkeypatch):
    fake_replies(monkeypatch, json.dumps(ANSWER))
    quest_id = client.post("/v1/quests", json=ERROR).json()["quest_id"]

    def down(url, **kwargs):
        raise httpx.ConnectError("down")

    monkeypatch.setattr(chat.httpx, "post", down)
    response = client.post(f"/v1/quests/{quest_id}/chat", json={"message": "Hi"}, headers=hero())
    assert response.json()["messages"][-1]["body"] == chat.FALLBACK_REPLY


def test_relevant_knowledge(client):
    assert {k["category"] for k in db.relevant_knowledge("ELECTRICAL", "Panel B")} == {"ELECTRICAL"}
    # A place named in the hint is included even if the category differs.
    places = {k["location_key"] for k in db.relevant_knowledge("ELECTRICAL", "Server Room 2B")}
    assert places == {"Panel C", "Server Room 2B"}
    assert len(db.relevant_knowledge("GENERAL", "")) == 3


@pytest.mark.skipif(not model_available(), reason="Ollama model not available")
def test_live_answer(client):
    quest_id = client.post("/v1/quests", json=ERROR).json()["quest_id"]
    reply = client.post(
        f"/v1/quests/{quest_id}/chat",
        json={"message": "Wo finde ich den Schaltschrank?"},
        headers=hero(),
    ).json()["messages"][-1]["body"]
    assert "Panel C" in reply
