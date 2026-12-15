"""Slice 2: quest polling and claiming."""

import json

import pytest
from fastapi.testclient import TestClient

import main
from test_slice1 import ANSWER, ERROR, fake_ollama


@pytest.fixture
def client():
    with TestClient(main.app) as c:
        c.post("/v1/demo/reset")
        yield c


def create(client, monkeypatch) -> str:
    fake_ollama(monkeypatch, json.dumps(ANSWER))
    return client.post("/v1/quests", json=ERROR).json()["quest_id"]


def hero(hero_id: str) -> dict:
    return {"X-Hero-Id": hero_id}


def test_list_is_limited_to_own_quests(client, monkeypatch):
    quest_id = create(client, monkeypatch)

    alex = client.get("/v1/quests", headers=hero("hero_alex")).json()
    assert [q["id"] for q in alex["quests"]] == [quest_id]
    assert alex["total_points"] == 0
    assert client.get("/v1/quests", headers=hero("hero_elena")).json()["quests"] == []
    # A hero cannot look at someone else by asking for them.
    other = client.get("/v1/quests", params={"hero_id": "hero_alex"}, headers=hero("hero_elena"))
    assert other.json()["quests"] == []
    assert client.get("/v1/quests").status_code == 401
    assert client.get("/v1/quests", params={"status": "IN_PROGRESS"}, headers=hero("hero_alex")).json()["quests"] == []


def test_detail_has_messages(client, monkeypatch):
    quest_id = create(client, monkeypatch)
    detail = client.get(f"/v1/quests/{quest_id}").json()
    assert detail["id"] == quest_id
    assert detail["messages"] == []
    assert client.get("/v1/quests/missing").status_code == 404


def test_claim(client, monkeypatch):
    quest_id = create(client, monkeypatch)
    url = f"/v1/quests/{quest_id}/claim"

    assert client.post(url).status_code == 401
    assert client.post(url, headers=hero("hero_elena")).status_code == 403
    assert client.post("/v1/quests/missing/claim", headers=hero("hero_alex")).status_code == 404

    claimed = client.post(url, headers=hero("hero_alex"))
    assert claimed.status_code == 200
    assert claimed.json()["status"] == "IN_PROGRESS"
    state = client.app.state.graph.get_state({"configurable": {"thread_id": quest_id}})
    assert state.values["status"] == "IN_PROGRESS"
    assert state.next == ("await_hero_action",)

    assert client.post(url, headers=hero("hero_alex")).status_code == 409
