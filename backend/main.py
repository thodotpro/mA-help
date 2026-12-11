"""mAIhelp – FastAPI backend entry point."""

import logging
import os
import sqlite3
import uuid
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

import db
from graph import build_graph, initial_state

OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://ollama:11434")

logger = logging.getLogger("uvicorn.error")


@asynccontextmanager
async def lifespan(app: FastAPI):
    db.init_db()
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
