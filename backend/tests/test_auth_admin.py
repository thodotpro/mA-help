"""Sign-in, roles and the admin API (PRD chapters 8 story 5 and 12)."""

import json

import pytest
from fastapi.testclient import TestClient

import auth
import db
from main import app
from tests.test_claim import create


@pytest.fixture
def client():
    with TestClient(app) as c:
        c.post("/v1/demo/reset")
        yield c
        c.post("/v1/demo/reset")


def login(client, user_id) -> dict:
    token = client.post("/v1/auth/demo-login", json={"user_id": user_id}).json()["token"]
    return {"Authorization": f"Bearer {token}"}


def test_token_roundtrip_expiry_and_tampering():
    token = auth.issue_token("hero_alex", now=1000)
    assert auth.verify_token(token, now=1001) == "hero_alex"
    assert auth.verify_token(token, now=1000 + auth.TOKEN_TTL_SECONDS + 1) is None
    assert auth.verify_token(token[:-4] + "AAAA") is None
    assert auth.verify_token("garbage") is None


def test_login_and_me(client):
    users = client.get("/v1/auth/demo-users").json()
    assert {u["id"]: u["role"] for u in users}["admin_dana"] == "admin"
    assert client.post("/v1/auth/demo-login", json={"user_id": "nobody"}).status_code == 404
    assert client.get("/v1/me").status_code == 401
    assert client.get("/v1/me", headers={"Authorization": "Bearer nope"}).status_code == 401
    me = client.get("/v1/me", headers=login(client, "hero_elena")).json()
    assert me["role"] == "hero" and "network_ops" in me["skills"]


def test_hero_changes_only_looks_and_availability(client):
    h = login(client, "hero_alex")
    updated = client.patch(
        "/v1/me", json={"avatar": "data:image/jpeg;base64,/9j/AAAA", "nickname": " Sparky ", "skills": ["general"], "role": "admin"}, headers=h
    ).json()
    assert updated["avatar"].startswith("data:image/jpeg;base64,") and updated["nickname"] == "Sparky"
    assert updated["role"] == "hero" and "electrician" in updated["skills"]  # extra fields ignored
    assert client.patch("/v1/me", json={"is_available": False}, headers=h).json()["is_available"] is False


def test_unavailable_hero_gets_no_quest(client, monkeypatch):
    client.patch("/v1/me", json={"is_available": False}, headers=login(client, "hero_alex"))
    quest = create(client, monkeypatch)  # breaker quest, normally Alex
    assert db.get_quest(quest)["assigned_hero_id"] != "hero_alex"
    client.patch("/v1/me", json={"is_available": True}, headers=login(client, "hero_alex"))


def test_admin_endpoints_need_admin(client):
    hero = login(client, "hero_alex")
    for method, path in [("get", "/v1/admin/knowledge"), ("get", "/v1/admin/audit"),
                         ("get", "/v1/admin/ledger"), ("get", "/v1/admin/settings")]:
        assert getattr(client, method)(path, headers=hero).status_code == 403
        assert getattr(client, method)(path).status_code == 401
    assert client.patch("/v1/admin/employees/hero_alex", json={"skills": ["general"]}, headers=hero).status_code == 403


def test_admin_cannot_take_quests_or_be_routed(client, monkeypatch):
    admin = login(client, "admin_dana")
    assert client.post("/v1/quests/x/claim", headers=admin).status_code == 403
    assert "admin_dana" not in [h["id"] for h in db.heroes_with_load()]


def test_admin_assigns_skills_and_it_is_logged(client, monkeypatch):
    admin = login(client, "admin_dana")
    r = client.patch("/v1/admin/employees/hero_elena", json={"skills": ["electrician", "general"]}, headers=admin)
    assert r.status_code == 200 and r.json()["rpg_class"] == "Volt Mage"
    entry = client.get("/v1/admin/audit", headers=admin).json()[0]
    assert entry["action"] == "employee_updated" and entry["actor_id"] == "admin_dana"
    assert entry["detail"]["before"]["skills"] != entry["detail"]["after"]["skills"]
    client.patch("/v1/admin/employees/hero_elena", json={"skills": ["network_ops", "general"]}, headers=admin)


def test_admin_cannot_demote_self_and_creates_employees(client):
    admin = login(client, "admin_dana")
    assert client.patch("/v1/admin/employees/admin_dana", json={"role": "hero"}, headers=admin).status_code == 409
    body = {"id": "hero_new1", "display_name": "Neu", "skills": ["network_ops", "general"]}
    created = client.post("/v1/admin/employees", json=body, headers=admin)
    assert created.status_code == 201 and created.json()["rpg_class"] == "Network Ranger"
    assert client.post("/v1/admin/employees", json=body, headers=admin).status_code == 409


def test_site_knowledge_deactivation_reaches_the_chat_context(client):
    admin = login(client, "admin_dana")
    entry = client.post("/v1/admin/knowledge", headers=admin,
                        json={"category": "NETWORK", "location_key": "Rack 9", "instructions": "Rack 9 ist neu."}).json()
    assert any(k["location_key"] == "Rack 9" for k in db.relevant_knowledge("NETWORK", ""))
    client.patch(f"/v1/admin/knowledge/{entry['id']}", json={"is_active": False}, headers=admin)
    assert not any(k["location_key"] == "Rack 9" for k in db.relevant_knowledge("NETWORK", ""))
    assert client.patch("/v1/admin/knowledge/9999", json={"is_active": False}, headers=admin).status_code == 404


def test_hero_cannot_open_someone_elses_quest(client, monkeypatch):
    quest = create(client, monkeypatch)  # Alex's
    assert client.get(f"/v1/quests/{quest}", headers=login(client, "hero_alex")).status_code == 200
    assert client.get(f"/v1/quests/{quest}", headers=login(client, "hero_elena")).status_code == 403
    assert client.get(f"/v1/quests/{quest}", headers=login(client, "admin_dana")).status_code == 200
    all_quests = client.get("/v1/quests", headers=login(client, "admin_dana")).json()["quests"]
    assert [q["id"] for q in all_quests] == [quest]


def test_leaderboard_modes(client):
    admin = login(client, "admin_dana")
    alex = login(client, "hero_alex")
    client.put("/v1/admin/settings", json={"leaderboard_mode": "off"}, headers=admin)
    assert client.get("/v1/leaderboard", headers=alex).json()["entries"] == []
    client.put("/v1/admin/settings", json={"leaderboard_mode": "anonymous"}, headers=admin)
    rows = client.get("/v1/leaderboard", headers=alex).json()["entries"]
    assert any(r["you"] for r in rows) and not any("Elena" in r["name"] for r in rows)
    client.put("/v1/admin/settings", json={"leaderboard_mode": "named"}, headers=admin)
    assert any("Elena" in r["name"] for r in client.get("/v1/leaderboard", headers=alex).json()["entries"])
    assert client.put("/v1/admin/settings", json={"leaderboard_mode": "x"}, headers=admin).status_code == 422
    client.put("/v1/admin/settings", json={"leaderboard_mode": "anonymous"}, headers=admin)


def test_system_api_key_when_configured(client, monkeypatch):
    import main
    monkeypatch.setattr(main, "SYSTEM_API_KEY", "k1")
    body = {"source_system": "ERP", "raw_error": "x", "location_hint": "y"}
    assert client.post("/v1/quests", json=body).status_code == 401
    assert client.post("/v1/quests", json=body, headers={"X-API-Key": "wrong"}).status_code == 401


def test_profile_picture_must_be_a_jpeg(client):
    h = login(client, "hero_alex")
    assert client.patch("/v1/me", json={"avatar": "data:text/html;base64,AAAA"}, headers=h).status_code == 422
    assert client.patch("/v1/me", json={"avatar": "javascript:alert(1)"}, headers=h).status_code == 422
    assert client.patch("/v1/me", json={"avatar": ""}, headers=h).json()["avatar"] == ""
