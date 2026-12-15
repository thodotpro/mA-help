"""Slice 4: points and resolution."""

import json

import pytest
from fastapi.testclient import TestClient

import db
import main
from test_slice1 import ANSWER, ERROR, fake_ollama
from test_verify import FAIL, PASS, submit, verdict_replies


@pytest.fixture
def client():
    with TestClient(main.app) as c:
        c.post("/v1/demo/reset")
        yield c


def solve(client, monkeypatch, *verdicts) -> tuple[str, dict]:
    fake_ollama(monkeypatch, json.dumps(ANSWER), *[r for v in verdicts for r in verdict_replies(v)])
    quest_id = client.post("/v1/quests", json=ERROR).json()["quest_id"]
    return quest_id, submit(client, quest_id).json()


def alex(client) -> dict:
    return next(h for h in client.get("/v1/heroes", headers={"X-Hero-Id": "hero_alex"}).json() if h["id"] == "hero_alex")


def test_resolving_pays_the_bounty(client, monkeypatch):
    quest_id, result = solve(client, monkeypatch, PASS)
    assert (result["verified"], result["points_awarded"], result["princess_reply"]) == (True, 150, "My hero!")

    with db.connect() as conn:
        ledger = [dict(r) for r in conn.execute("SELECT * FROM points_ledger")]
    assert [(r["hero_id"], r["quest_id"], r["delta_points"]) for r in ledger] == [("hero_alex", quest_id, 150)]
    assert alex(client)["total_points"] == 150

    quest = db.get_quest(quest_id)
    assert quest["status"] == "RESOLVED" and quest["resolved_at"]
    assert "+150 Bonuspunkte" in db.get_messages(quest_id)[-1]["body"]
    # The workflow is finished: nothing more can be sent.
    assert submit(client, quest_id).status_code == 409


def test_no_points_for_a_failed_photo(client, monkeypatch):
    _, result = solve(client, monkeypatch, FAIL)
    assert result["points_awarded"] == 0
    assert alex(client)["total_points"] == 0


def test_award_is_paid_once(client, monkeypatch):
    quest_id, _ = solve(client, monkeypatch, PASS)
    assert db.award_points(quest_id, "hero_alex", 150, "again", "again") is False
    assert alex(client)["total_points"] == 150


def test_reset_clears_points(client, monkeypatch):
    solve(client, monkeypatch, PASS)
    client.post("/v1/demo/reset")
    assert alex(client)["total_points"] == 0
    with db.connect() as conn:
        assert conn.execute("SELECT COUNT(*) FROM points_ledger").fetchone()[0] == 0
