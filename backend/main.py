"""mAIhelp – FastAPI backend entry point."""

import logging
import sqlite3
import uuid
from contextlib import asynccontextmanager

import httpx
from typing import Annotated

from fastapi import FastAPI, Header, HTTPException, Request, Response
from langgraph.types import Command
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

import db
import uploads
from classify import OLLAMA_BASE_URL
from graph import build_graph, initial_state

logger = logging.getLogger("uvicorn.error")


@asynccontextmanager
async def lifespan(app: FastAPI):
    db.init_db()
    uploads.UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db.DB_PATH, check_same_thread=False)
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
# Quests
# ---------------------------------------------------------------------------

class QuestCreate(BaseModel):
    source_system: str = Field(min_length=1)
    raw_error: str = Field(min_length=1)
    location_hint: str
    callback_url: str | None = None


@app.post("/v1/quests", status_code=201)
def create_quest(body: QuestCreate, request: Request):
    quest_id = str(uuid.uuid4())
    request.app.state.graph.invoke(
        initial_state(quest_id=quest_id, **body.model_dump()),
        config={"configurable": {"thread_id": quest_id}},
    )
    return {"quest_id": quest_id, **db.get_quest(quest_id)}


HeroId = Annotated[str | None, Header()]


@app.get("/v1/quests")
def list_quests(hero_id: str | None = None, status: str | None = None, x_hero_id: HeroId = None):
    """Quests for a hero (query parameter or X-Hero-Id header), or all quests."""
    hero_id = hero_id or x_hero_id
    total_points = None
    if hero_id:
        hero = next((h for h in db.list_heroes() if h["id"] == hero_id), None)
        if hero is None:
            raise HTTPException(404, f"Unknown hero {hero_id}")
        total_points = hero["total_points"]
    return {"quests": db.list_quests(hero_id, status), "total_points": total_points}


@app.get("/v1/quests/{quest_id}")
def get_quest(quest_id: str):
    quest = db.get_quest(quest_id)
    if quest is None:
        raise HTTPException(404, "Quest not found")
    return {**quest, "messages": db.get_messages(quest_id)}


@app.post("/v1/quests/{quest_id}/claim")
def claim_quest(quest_id: str, request: Request, x_hero_id: HeroId = None):
    if not x_hero_id:
        raise HTTPException(400, "X-Hero-Id header required")
    quest = db.get_quest(quest_id)
    if quest is None:
        raise HTTPException(404, "Quest not found")
    if quest["assigned_hero_id"] != x_hero_id:
        raise HTTPException(403, "Quest is assigned to another hero")
    if quest["status"] != "WAITING_FOR_HERO":
        raise HTTPException(409, f"Quest cannot be claimed in status {quest['status']}")
    request.app.state.graph.invoke(
        Command(resume={"type": "claim", "hero_id": x_hero_id}),
        config={"configurable": {"thread_id": quest_id}},
    )
    return db.get_quest(quest_id)


def authorize_hero_action(quest_id: str, graph, x_hero_id: str | None) -> dict:
    """Checks shared by chat and photo: known hero, own quest, workflow waiting for the hero."""
    if not x_hero_id:
        raise HTTPException(400, "X-Hero-Id header required")
    quest = db.get_quest(quest_id)
    if quest is None:
        raise HTTPException(404, "Quest not found")
    if quest["assigned_hero_id"] != x_hero_id:
        raise HTTPException(403, "Quest is assigned to another hero")
    state = graph.get_state({"configurable": {"thread_id": quest_id}})
    if state.next != ("await_hero_action",):
        raise HTTPException(409, f"Quest cannot take this action in status {quest['status']}")
    return quest


class ChatMessage(BaseModel):
    message: str = Field(min_length=1, max_length=1000)


@app.post("/v1/quests/{quest_id}/chat")
def chat(quest_id: str, body: ChatMessage, request: Request, x_hero_id: HeroId = None):
    graph = request.app.state.graph
    authorize_hero_action(quest_id, graph, x_hero_id)
    config = {"configurable": {"thread_id": quest_id}}
    graph.invoke(Command(resume={"type": "question", "text": body.message}), config)
    return {"messages": db.get_messages(quest_id)}


class PhotoUpload(BaseModel):
    image_base64: str = Field(min_length=1)
    note: str | None = Field(default=None, max_length=500)


@app.post("/v1/quests/{quest_id}/photo")
def upload_photo(quest_id: str, body: PhotoUpload, request: Request, x_hero_id: HeroId = None):
    graph = request.app.state.graph
    quest = authorize_hero_action(quest_id, graph, x_hero_id)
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
# Heroes & demo utilities
# ---------------------------------------------------------------------------

@app.get("/v1/heroes")
def get_heroes():
    return db.list_heroes()


@app.post("/v1/demo/reset")
def reset_demo():
    db.reset_demo()
    return {"status": "reset"}


# ---------------------------------------------------------------------------
# TODO: Register future route modules here
# ---------------------------------------------------------------------------
