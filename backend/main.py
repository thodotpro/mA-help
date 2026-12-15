"""mAIhelp – FastAPI backend entry point."""

import re
import logging
import sqlite3
import threading
import uuid
from contextlib import asynccontextmanager

import httpx
import os
from typing import Annotated, Literal

from fastapi import Depends, FastAPI, Header, HTTPException, Request, Response
from langgraph.types import Command
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

import auth
import db
import uploads
from classify import OLLAMA_BASE_URL, SKILL_BY_CATEGORY, select_hero, warm_up
from graph import build_graph, initial_state

logger = logging.getLogger("uvicorn.error")


@asynccontextmanager
async def lifespan(app: FastAPI):
    db.init_db()
    uploads.UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db.DB_PATH, check_same_thread=False)
    if os.getenv("MAIHELP_WARM_UP", "1") == "1":
        # In the background, so the API answers right away while the model loads.
        threading.Thread(target=warm_up, daemon=True).start()
    try:
        app.state.graph = build_graph(conn)
        yield
    finally:
        conn.close()


app = FastAPI(title="mAIhelp Backend", version="0.1.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ---------------------------------------------------------------------------
# Health
# ---------------------------------------------------------------------------

async def ollama_reachable() -> bool:
    try:
        async with httpx.AsyncClient(timeout=2.0) as client:
            (await client.get(f"{OLLAMA_BASE_URL}/api/tags")).raise_for_status()
    except httpx.HTTPError as exc:
        logger.warning("Ollama not reachable at %s: %r", OLLAMA_BASE_URL, exc)
        return False
    return True


@app.get("/v1/health")
async def health(response: Response):
    try:
        db.ping()
        db_ok = True
    except sqlite3.Error as exc:
        logger.warning("Database check failed: %r", exc)
        db_ok = False
    ollama_ok = await ollama_reachable()

    if not (db_ok and ollama_ok):
        response.status_code = 503
    return {
        "status": "healthy" if db_ok and ollama_ok else "unhealthy",
        "service": "maihelp-backend",
        "checks": {"database": db_ok, "ollama": ollama_ok},
    }


# ---------------------------------------------------------------------------
# Sign-in and roles
# ---------------------------------------------------------------------------

# Roles: hero and signer work on quests, admin manages people and knowledge, and the
# connected systems (role "system") use one API key instead of a person's token.
DEMO_MODE = os.getenv("MAIHELP_DEMO_MODE", "1") == "1"  # demo login, open demo reset
SYSTEM_API_KEY = os.getenv("MAIHELP_SYSTEM_API_KEY")  # unset = connected systems unchecked
# Only for old scripts and tests: trust a plain X-Hero-Id header. Never enable in production.
ALLOW_HERO_HEADER = os.getenv("MAIHELP_ALLOW_HERO_HEADER") == "1"

HeroId = Annotated[str | None, Header()]


def current_user(
    authorization: Annotated[str | None, Header()] = None, x_hero_id: HeroId = None
) -> dict | None:
    """The signed-in person, None if nobody is, 401 if the token is bad."""
    user_id = None
    if authorization:
        user_id = auth.verify_token(authorization.removeprefix("Bearer ").strip())
        if user_id is None:
            raise HTTPException(401, "Invalid or expired token")
    elif ALLOW_HERO_HEADER and x_hero_id:
        user_id = x_hero_id
    if user_id is None:
        return None
    user = db.get_user(user_id)
    if user is None:
        raise HTTPException(401, "Unknown user")
    return user


User = Annotated[dict | None, Depends(current_user)]


def require_user(user: User) -> dict:
    if user is None:
        raise HTTPException(401, "Sign in required")
    return user


def require_admin(user: Annotated[dict, Depends(require_user)]) -> dict:
    if user["role"] != "admin":
        raise HTTPException(403, "Admin role required")
    return user


def require_hero(user: Annotated[dict, Depends(require_user)]) -> dict:
    if user["role"] == "admin":
        raise HTTPException(403, "Admins do not take quests")
    return user


def check_system(x_api_key: Annotated[str | None, Header()] = None) -> None:
    if SYSTEM_API_KEY and x_api_key != SYSTEM_API_KEY:
        raise HTTPException(401, "Valid X-API-Key required")


class DemoLogin(BaseModel):
    user_id: str


def require_demo() -> None:
    if not DEMO_MODE:
        raise HTTPException(404, "Demo login is disabled")


@app.get("/v1/auth/demo-users", dependencies=[Depends(require_demo)])
def demo_users():
    """Accounts the demo login offers; stands in for the SSO account picker."""
    return [
        {"id": u["id"], "display_name": u["display_name"], "role": u["role"]}
        for u in db.list_heroes(include_admins=True)
    ]


@app.post("/v1/auth/demo-login", dependencies=[Depends(require_demo)])
def demo_login(body: DemoLogin):
    user = db.get_user(body.user_id)
    if user is None:
        raise HTTPException(404, "Unknown user")
    return {"token": auth.issue_token(user["id"]), "user": user}


@app.get("/v1/me")
def me(user: Annotated[dict, Depends(require_user)]):
    return {**user, "open_quests": db.count_open_quests(user["id"])}


class ProfileUpdate(BaseModel):
    """What a person may change about themselves: looks and availability, never role or skills."""

    # A small JPEG as data URL (the app sends 160x160) or "" to remove the picture.
    avatar: str | None = Field(default=None, max_length=60_000)
    nickname: str | None = Field(default=None, max_length=30)
    is_available: bool | None = None


@app.patch("/v1/me")
def update_me(body: ProfileUpdate, user: Annotated[dict, Depends(require_user)]):
    fields = body.model_dump(exclude_none=True)
    avatar = fields.get("avatar")
    if avatar and not re.fullmatch(r"data:image/jpeg;base64,[A-Za-z0-9+/=]+", avatar):
        raise HTTPException(422, "Profile picture must be a JPEG image")
    if "nickname" in fields:
        fields["nickname"] = fields["nickname"].strip() or None
    db.update_user(user["id"], fields)
    if "is_available" in fields:
        route_waiting_quests()
        db.audit(user["id"], "availability", user["id"], {"is_available": fields["is_available"]})
    return db.get_user(user["id"])


@app.get("/v1/me/ledger")
def my_ledger(user: Annotated[dict, Depends(require_hero)]):
    return db.list_ledger(user["id"])


@app.get("/v1/leaderboard")
def leaderboard(user: Annotated[dict, Depends(require_user)]):
    """Ranking as far as the works agreement allows: off, anonymous or with names."""
    mode = db.get_setting("leaderboard_mode")
    if mode == "off":
        return {"mode": mode, "entries": []}
    ranked = sorted(db.list_heroes(), key=lambda h: -h["total_points"])
    entries = [
        {
            "rank": i,
            "name": (h["nickname"] or h["display_name"]) if mode == "named" or h["id"] == user["id"] else f"Hero {i}",
            "avatar": h["avatar"] if mode == "named" or h["id"] == user["id"] else "",
            "points": h["total_points"],
            "you": h["id"] == user["id"],
        }
        for i, h in enumerate(ranked, start=1)
    ]
    return {"mode": mode, "entries": entries}


# ---------------------------------------------------------------------------
# Quests
# ---------------------------------------------------------------------------

class QuestCreate(BaseModel):
    source_system: str = Field(min_length=1)
    raw_error: str = Field(min_length=1)
    location_hint: str
    callback_url: str | None = None


def start_quest(body: QuestCreate, request: Request) -> dict:
    quest_id = str(uuid.uuid4())
    request.app.state.graph.invoke(
        initial_state(quest_id=quest_id, **body.model_dump()),
        config={"configurable": {"thread_id": quest_id}},
    )
    return {"quest_id": quest_id, **db.get_quest(quest_id)}


@app.post("/v1/quests", status_code=201, dependencies=[Depends(check_system)])
def create_quest(body: QuestCreate, request: Request):
    """Called by the connected systems (X-API-Key, if one is configured)."""
    return start_quest(body, request)


@app.get("/v1/config")
def public_config():
    """Lets the app know whether it runs as a demo (simulator and demo login visible)."""
    return {"demo_mode": DEMO_MODE}


@app.post("/v1/admin/quests", status_code=201, dependencies=[Depends(require_demo)])
def create_demo_quest(
    body: QuestCreate, request: Request, admin: Annotated[dict, Depends(require_admin)]
):
    """Demo only: the admin page plays the connected system. In production, quests arrive
    through POST /v1/quests from the building or monitoring system, never from a person."""
    quest = start_quest(body, request)
    db.audit(admin["id"], "quest_created", quest["quest_id"], {"source_system": body.source_system})
    return quest


@app.get("/v1/quests")
def list_quests(user: Annotated[dict, Depends(require_user)], hero_id: str | None = None, status: str | None = None):
    """A hero sees only their own quests; an admin sees all (optionally of one hero)."""
    if user["role"] != "admin":
        return {"quests": db.list_quests(user["id"], status), "total_points": user["total_points"]}
    total_points = None
    if hero_id:
        hero = db.get_user(hero_id)
        if hero is None:
            raise HTTPException(404, f"Unknown hero {hero_id}")
        total_points = hero["total_points"]
    return {"quests": db.list_quests(hero_id, status), "total_points": total_points}


@app.get("/v1/quests/{quest_id}")
def get_quest(quest_id: str, user: User, x_api_key: Annotated[str | None, Header()] = None):
    """Own quest for a hero, any quest for an admin, any quest for a connected system."""
    quest = db.get_quest(quest_id)
    if user is None:
        check_system(x_api_key)
    if quest is None:
        raise HTTPException(404, "Quest not found")
    if user is not None and user["role"] != "admin" and quest["assigned_hero_id"] != user["id"]:
        raise HTTPException(403, "Quest is assigned to another hero")
    return {**quest, "messages": db.get_messages(quest_id)}


@app.post("/v1/quests/{quest_id}/claim")
def claim_quest(quest_id: str, request: Request, user: Annotated[dict, Depends(require_hero)]):
    quest = db.get_quest(quest_id)
    if quest is None:
        raise HTTPException(404, "Quest not found")
    if quest["assigned_hero_id"] != user["id"]:
        raise HTTPException(403, "Quest is assigned to another hero")
    if quest["status"] != "WAITING_FOR_HERO":
        raise HTTPException(409, f"Quest cannot be claimed in status {quest['status']}")
    if not is_prepared(request.app.state.graph, quest_id):
        raise HTTPException(409, "The quest is still being prepared. Please try again in a moment.")
    request.app.state.graph.invoke(
        Command(resume={"type": "claim", "hero_id": user["id"]}),
        config={"configurable": {"thread_id": quest_id}},
    )
    return db.get_quest(quest_id)


def is_prepared(graph, quest_id: str) -> bool:
    """True once the workflow waits for a person; before that the quest text is still being written."""
    state = graph.get_state({"configurable": {"thread_id": quest_id}})
    return state.next == ("await_hero_action",)


def authorize_hero_action(quest_id: str, graph, user: dict) -> dict:
    """Checks shared by chat and photo: own quest, workflow waiting for the hero."""
    quest = db.get_quest(quest_id)
    if quest is None:
        raise HTTPException(404, "Quest not found")
    if quest["assigned_hero_id"] != user["id"]:
        raise HTTPException(403, "Quest is assigned to another hero")
    state = graph.get_state({"configurable": {"thread_id": quest_id}})
    if state.next != ("await_hero_action",):
        raise HTTPException(409, f"Quest cannot take this action in status {quest['status']}")
    return quest


class ChatMessage(BaseModel):
    message: str = Field(min_length=1, max_length=1000)


@app.post("/v1/quests/{quest_id}/chat")
def chat(
    quest_id: str, body: ChatMessage, request: Request, user: Annotated[dict, Depends(require_hero)]
):
    graph = request.app.state.graph
    authorize_hero_action(quest_id, graph, user)
    config = {"configurable": {"thread_id": quest_id}}
    graph.invoke(Command(resume={"type": "question", "text": body.message}), config)
    return {"messages": db.get_messages(quest_id)}


class PhotoUpload(BaseModel):
    image_base64: str = Field(min_length=1)
    note: str | None = Field(default=None, max_length=500)


@app.post("/v1/quests/{quest_id}/photo")
def upload_photo(
    quest_id: str, body: PhotoUpload, request: Request, user: Annotated[dict, Depends(require_hero)]
):
    graph = request.app.state.graph
    authorize_hero_action(quest_id, graph, user)
    try:
        path = uploads.save_proof(quest_id, body.image_base64)
    except uploads.PhotoTooLarge as exc:
        raise HTTPException(413, str(exc)) from exc
    except uploads.InvalidPhoto as exc:
        raise HTTPException(422, str(exc)) from exc
    graph.invoke(
        Command(resume={"type": "photo", "path": str(path), "note": body.note}),
        config={"configurable": {"thread_id": quest_id}},
    )
    status = db.get_quest(quest_id)["status"]
    # The last chat_history entry is the princess's verdict on this photo.
    history = graph.get_state({"configurable": {"thread_id": quest_id}}).values["chat_history"]
    return {
        "verified": status == "RESOLVED",
        "status": status,
        "princess_reply": history[-1].content if history else None,
        "points_awarded": db.points_for_quest(quest_id),
        "photo_path": str(path),
    }


# ---------------------------------------------------------------------------
# Administration (role admin): people, skills, site knowledge, settings, audit log
# ---------------------------------------------------------------------------

Admin = Annotated[dict, Depends(require_admin)]
KNOWN_SKILLS = ("electrician", "network_ops", "authorized_signer", "general")
Category = Literal["ELECTRICAL", "NETWORK", "SIGNATURE", "GENERAL"]


@app.get("/v1/heroes")
def get_heroes(user: Annotated[dict, Depends(require_user)]):
    """Colleagues with skills and points. Admins also see the administrators."""
    return db.list_heroes(include_admins=user["role"] == "admin")


class EmployeeUpdate(BaseModel):
    skills: list[Literal["electrician", "network_ops", "authorized_signer", "general"]] | None = None
    role: Literal["hero", "signer", "admin"] | None = None
    is_available: bool | None = None
    display_name: str | None = Field(default=None, min_length=1, max_length=60)


@app.patch("/v1/admin/employees/{user_id}")
def update_employee(user_id: str, body: EmployeeUpdate, admin: Admin):
    user = db.get_user(user_id)
    if user is None:
        raise HTTPException(404, "Unknown user")
    fields = body.model_dump(exclude_none=True)
    if fields.get("role") and fields["role"] != "admin" and user["id"] == admin["id"]:
        raise HTTPException(409, "Admins cannot remove their own admin role")
    if "skills" in fields:
        fields["skills"] = sorted(set(fields["skills"]))
        fields["rpg_class"] = db.rpg_class_for(fields["skills"])
    db.update_user(user_id, fields)
    route_waiting_quests()
    after = db.get_user(user_id)
    db.audit(admin["id"], "employee_updated", user_id, {
        "before": {k: user[k] for k in ("skills", "role", "is_available", "display_name")},
        "after": {k: after[k] for k in ("skills", "role", "is_available", "display_name")},
    })
    return after


def qualified_for(quest: dict, person: dict) -> bool:
    skill = SKILL_BY_CATEGORY.get(quest["error_category"] or "GENERAL", "general")
    return person["role"] != "admin" and skill in person["skills"]


def assign_to(quest: dict, person: dict, actor_id: str, how: str) -> None:
    """Hand a quest to a qualified person and tell the paused workflow about it."""
    db.set_assignment(quest["id"], person["id"])
    request_graph = app.state.graph
    request_graph.update_state(
        {"configurable": {"thread_id": quest["id"]}},
        {"assigned_hero_id": person["id"], "status": "WAITING_FOR_HERO", "escalation_reason": None},
        as_node="describe_quest",
    )
    db.audit(actor_id, how, quest["id"], {"from": quest["assigned_hero_id"], "to": person["id"]})


def route_waiting_quests() -> None:
    """Escalated quests go to the right person as soon as one becomes available."""
    for quest in db.list_quests(status="ESCALATED"):
        if "not sure" in (quest["escalation_reason"] or ""):
            continue  # an unsure AI needs a human decision, not just a free person
        if not is_prepared(app.state.graph, quest["id"]):
            continue
        skill = SKILL_BY_CATEGORY.get(quest["error_category"] or "GENERAL", "general")
        heroes = db.heroes_with_load()
        picked = select_hero(skill, 1.0, heroes)
        if picked:
            assign_to(quest, db.get_user(picked), "system", "quest_auto_assigned")


class AssignBody(BaseModel):
    hero_id: str


@app.post("/v1/admin/quests/{quest_id}/assign")
def assign_quest(quest_id: str, body: AssignBody, admin: Admin):
    """An admin picks the person for an escalated (or not yet accepted) quest."""
    quest = db.get_quest(quest_id)
    if quest is None:
        raise HTTPException(404, "Quest not found")
    if quest["status"] not in ("ESCALATED", "WAITING_FOR_HERO"):
        raise HTTPException(409, f"Quest cannot be reassigned in status {quest['status']}")
    if not is_prepared(app.state.graph, quest_id):
        raise HTTPException(409, "The quest is still being prepared. Please try again in a moment.")
    person = db.get_user(body.hero_id)
    if person is None:
        raise HTTPException(404, "Unknown user")
    if not qualified_for(quest, person):
        raise HTTPException(422, "This person does not have the skill for this quest")
    assign_to(quest, person, admin["id"], "quest_assigned")
    return db.get_quest(quest_id)


class EmployeeCreate(BaseModel):
    id: str = Field(pattern=r"^[a-z0-9_]{3,30}$")
    display_name: str = Field(min_length=1, max_length=60)
    skills: list[Literal["electrician", "network_ops", "authorized_signer", "general"]] = ["general"]
    role: Literal["hero", "signer", "admin"] = "hero"


@app.post("/v1/admin/employees", status_code=201)
def create_employee(body: EmployeeCreate, admin: Admin):
    if db.get_user(body.id):
        raise HTTPException(409, "User id already exists")
    db.create_user(body.id, body.display_name, sorted(set(body.skills)), body.role)
    db.audit(admin["id"], "employee_created", body.id, body.model_dump())
    return db.get_user(body.id)


@app.get("/v1/admin/knowledge")
def list_knowledge(admin: Admin):
    return db.list_knowledge()


class KnowledgeCreate(BaseModel):
    category: Category
    location_key: str = Field(min_length=1, max_length=80)
    instructions: str = Field(min_length=1, max_length=2000)


class KnowledgeUpdate(BaseModel):
    category: Category | None = None
    location_key: str | None = Field(default=None, min_length=1, max_length=80)
    instructions: str | None = Field(default=None, min_length=1, max_length=2000)
    is_active: bool | None = None


@app.post("/v1/admin/knowledge", status_code=201)
def create_knowledge(body: KnowledgeCreate, admin: Admin):
    entry_id = db.add_knowledge(body.category, body.location_key, body.instructions)
    db.audit(admin["id"], "knowledge_created", str(entry_id), body.model_dump())
    return db.get_knowledge(entry_id)


@app.patch("/v1/admin/knowledge/{entry_id}")
def update_knowledge(entry_id: int, body: KnowledgeUpdate, admin: Admin):
    before = db.get_knowledge(entry_id)
    if before is None:
        raise HTTPException(404, "Entry not found")
    fields = body.model_dump(exclude_none=True)
    if not fields:
        raise HTTPException(422, "Nothing to update")
    db.update_knowledge(entry_id, fields)
    after = db.get_knowledge(entry_id)
    db.audit(admin["id"], "knowledge_updated", str(entry_id), {"before": before, "after": after})
    return after


class SettingsUpdate(BaseModel):
    leaderboard_mode: Literal["off", "anonymous", "named"]


@app.get("/v1/admin/settings")
def get_settings(admin: Admin):
    return {"leaderboard_mode": db.get_setting("leaderboard_mode")}


@app.put("/v1/admin/settings")
def put_settings(body: SettingsUpdate, admin: Admin):
    before = db.get_setting("leaderboard_mode")
    db.set_setting("leaderboard_mode", body.leaderboard_mode)
    db.audit(admin["id"], "settings_updated", "leaderboard_mode",
             {"before": before, "after": body.leaderboard_mode})
    return {"leaderboard_mode": body.leaderboard_mode}


@app.get("/v1/admin/ledger")
def admin_ledger(admin: Admin):
    return db.list_ledger()


@app.get("/v1/admin/audit")
def admin_audit(admin: Admin):
    return db.list_audit()


# ---------------------------------------------------------------------------
# Demo utilities
# ---------------------------------------------------------------------------

@app.post("/v1/demo/reset")
def reset_demo(user: User):
    """Clear quests and points. Open in demo mode (for the scripts), otherwise admins only."""
    if not DEMO_MODE and (user is None or user["role"] != "admin"):
        raise HTTPException(403, "Admin role required")
    db.reset_demo()
    if user:
        db.audit(user["id"], "demo_reset", "all", {})
    return {"status": "reset"}
