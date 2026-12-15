"""Slice 4: photo upload."""

import base64
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import db
import main
import uploads
from test_slice1 import ANSWER, ERROR, fake_ollama

JPEG = b"\xff\xd8\xff\xe0" + b"\x00" * 64
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64


def b64(data: bytes) -> str:
    return base64.b64encode(data).decode()


@pytest.fixture
def quest(monkeypatch):
    with TestClient(main.app) as client:
        client.post("/v1/demo/reset")
        fake_ollama(monkeypatch, json.dumps(ANSWER))
        quest_id = client.post("/v1/quests", json=ERROR).json()["quest_id"]
        yield client, quest_id


def upload(client, quest_id, image, hero="hero_alex", **extra):
    return client.post(
        f"/v1/quests/{quest_id}/photo",
        json={"image_base64": image, **extra},
        headers={"X-Hero-Id": hero} if hero else {},
    )


def test_photo_is_stored_and_referenced_by_path(quest):
    client, quest_id = quest
    response = upload(client, quest_id, b64(JPEG), note="Breaker is on")
    assert response.status_code == 200

    path = Path(response.json()["photo_path"])
    assert path == uploads.UPLOADS_DIR / f"{quest_id}_proof.jpg"
    assert path.read_bytes() == JPEG
    assert db.get_quest(quest_id)["proof_photo_path"] == str(path)

    state = client.app.state.graph.get_state({"configurable": {"thread_id": quest_id}})
    assert state.values["latest_photo_path"] == str(path)
    assert b64(JPEG) not in json.dumps(state.values, default=str)  # no image in the checkpoint
    message = next(m for m in db.get_messages(quest_id) if m["sender"] == "HERO")
    assert (message["body"], message["image_path"]) == ("Breaker is on", str(path))


def test_retry_replaces_the_file(quest):
    client, quest_id = quest
    upload(client, quest_id, b64(JPEG))
    response = upload(client, quest_id, "data:image/png;base64," + b64(PNG))
    assert response.status_code == 200
    assert sorted(p.name for p in uploads.UPLOADS_DIR.glob(f"{quest_id}_proof.*")) == [
        f"{quest_id}_proof.png"
    ]


def test_rejects_bad_requests(quest):
    client, quest_id = quest
    assert upload(client, quest_id, "%%%").status_code == 422
    assert upload(client, quest_id, b64(b"just text")).status_code == 422
    assert upload(client, quest_id, b64(JPEG), hero=None).status_code == 401
    assert upload(client, quest_id, b64(JPEG), hero="hero_elena").status_code == 403
    assert upload(client, "missing", b64(JPEG)).status_code == 404
    too_big = b64(JPEG + b"\x00" * uploads.MAX_PHOTO_BYTES)
    assert upload(client, quest_id, too_big).status_code == 413
    assert not list(uploads.UPLOADS_DIR.glob(f"{quest_id}_proof.*"))
