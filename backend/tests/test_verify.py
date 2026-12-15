"""Slice 4: photo verification and resolution."""

import base64
import io
import json

import httpx
import pytest
from fastapi.testclient import TestClient
from PIL import Image

import db
import main
import verify
from test_slice1 import ANSWER, ERROR, fake_ollama

PASS = {"observed_details": "Breaker in ON position.", "passed": True, "princess_reply": "My hero!"}
FAIL = {"observed_details": "A blank sheet.", "passed": False, "princess_reply": "That paper is blank!"}


def photo(width=2000, blank=False) -> str:
    """A JPEG; unless blank it has structure (a flat picture is turned away before the model)."""
    image = Image.new("RGB", (width, width // 2), "white")
    if not blank:
        image = Image.effect_noise(image.size, 80).convert("RGB")
    buffer = io.BytesIO()
    image.save(buffer, format="JPEG")
    return base64.b64encode(buffer.getvalue()).decode()


def verdict_replies(verdict: dict) -> list[str]:
    """What the model says for one photo: first a description, then the judgement."""
    return [
        verdict["observed_details"],
        json.dumps({"passed": verdict["passed"], "princess_reply": verdict["princess_reply"]}),
    ]


@pytest.fixture
def client():
    with TestClient(main.app) as c:
        c.post("/v1/demo/reset")
        yield c


def start(client, monkeypatch, *verdicts, **extra) -> tuple[str, list]:
    replies = [r for v in verdicts for r in verdict_replies(v)]
    calls = fake_ollama(monkeypatch, json.dumps(ANSWER), json.dumps(ANSWER), *replies)  # route, describe, then photo
    quest_id = client.post("/v1/quests", json={**ERROR, **extra}).json()["quest_id"]
    return quest_id, calls


def submit(client, quest_id, image=None):
    return client.post(
        f"/v1/quests/{quest_id}/photo",
        json={"image_base64": image or photo()},
        headers={"X-Hero-Id": "hero_alex"},
    )


def test_good_photo_resolves_the_quest(client, monkeypatch):
    quest_id, calls = start(client, monkeypatch, PASS)
    result = submit(client, quest_id).json()
    assert (result["verified"], result["status"], result["princess_reply"]) == (True, "RESOLVED", "My hero!")
    assert db.get_quest(quest_id)["status"] == "RESOLVED"

    # Step 1 gets a downscaled image but not the task; step 2 gets the task and the description.
    describe, judge = calls[-2], calls[-1]
    assert ANSWER["verification_criteria"] not in describe["prompt"]
    assert Image.open(io.BytesIO(base64.b64decode(describe["images"][0]))).width == verify.VISION_MAX_WIDTH
    assert "images" not in judge
    assert ANSWER["verification_criteria"] in judge["prompt"] and PASS["observed_details"] in judge["prompt"]


def test_blank_photo_is_rejected_without_the_model(client, monkeypatch):
    quest_id, calls = start(client, monkeypatch)
    before = len(calls)
    result = submit(client, quest_id, photo(blank=True)).json()
    assert (result["verified"], result["status"]) == (False, "NEEDS_RETRY")
    assert result["princess_reply"] == verify.BLANK.princess_reply
    assert len(calls) == before  # no model call


def test_bad_photo_asks_for_a_retry_then_accepts_the_next(client, monkeypatch):
    quest_id, _ = start(client, monkeypatch, FAIL, PASS)
    first = submit(client, quest_id).json()
    assert (first["verified"], first["status"], first["princess_reply"]) == (
        False, "NEEDS_RETRY", "That paper is blank!"
    )
    state = client.app.state.graph.get_state({"configurable": {"thread_id": quest_id}})
    assert state.next == ("await_hero_action",)
    assert state.values["verification_feedback"] == "A blank sheet."
    assert state.values["chat_history"][-1].content == "That paper is blank!"

    # The "retry" reply order matters: the second call gets the PASS verdict.
    second = submit(client, quest_id).json()
    assert (second["verified"], second["status"]) == (True, "RESOLVED")
    senders = [m["sender"] for m in db.get_messages(quest_id)]
    assert senders == ["HERO", "AI_PRINCESS", "HERO", "AI_PRINCESS", "AI_PRINCESS"]  # last: victory


def test_unreadable_answers_never_pass(client, monkeypatch):
    quest_id, calls = start(client, monkeypatch)
    fake_ollama(monkeypatch, "not json")
    result = submit(client, quest_id).json()
    assert (result["verified"], result["status"]) == (False, "NEEDS_RETRY")
    assert result["princess_reply"] == verify.UNREADABLE.princess_reply


def test_callback_must_confirm(client, monkeypatch):
    def reply(body, status=200):
        return lambda url, **kw: httpx.Response(status, json=body, request=httpx.Request("GET", url))

    quest_id, _ = start(client, monkeypatch, PASS, PASS, callback_url="http://monitor/health")
    monkeypatch.setattr(verify.httpx, "get", reply({"healthy": False}))
    result = submit(client, quest_id).json()
    assert (result["verified"], result["status"]) == (False, "NEEDS_RETRY")
    assert result["princess_reply"] == verify.EXTERNAL_FAILED_REPLY

    monkeypatch.setattr(verify.httpx, "get", reply({"healthy": True}))
    assert submit(client, quest_id).json()["verified"] is True


def test_external_check():
    assert verify.external_check(None) is True
