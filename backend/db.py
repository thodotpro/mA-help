"""SQLite schema, seed data and connection helpers (PRD section 4)."""

import json
import os
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

DB_PATH = Path(os.getenv("MAIHELP_DB_PATH", "/app/data/maihelp.db"))

SCHEMA = """
CREATE TABLE IF NOT EXISTS heroes (
    id TEXT PRIMARY KEY,
    display_name TEXT NOT NULL,
    rpg_class TEXT NOT NULL,
    skills_json TEXT NOT NULL,
    is_available INTEGER DEFAULT 1,
    total_points INTEGER DEFAULT 0
);

CREATE TABLE IF NOT EXISTS quests (
    id TEXT PRIMARY KEY,
    source_system TEXT NOT NULL,
    raw_error TEXT NOT NULL,
    location_hint TEXT,
    error_category TEXT,
    assigned_hero_id TEXT REFERENCES heroes(id),
    quest_title TEXT,
    princess_message TEXT,
    verification_criteria TEXT,
    bounty_points INTEGER DEFAULT 50,
    status TEXT NOT NULL,
    proof_photo_path TEXT,
    created_at TEXT DEFAULT (datetime('now')),
    resolved_at TEXT
);

CREATE TABLE IF NOT EXISTS quest_messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    quest_id TEXT NOT NULL REFERENCES quests(id),
    sender TEXT NOT NULL,
    body TEXT NOT NULL,
    image_path TEXT,
    created_at TEXT DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS points_ledger (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    hero_id TEXT NOT NULL REFERENCES heroes(id),
    quest_id TEXT NOT NULL REFERENCES quests(id),
    delta_points INTEGER NOT NULL,
    reason TEXT NOT NULL,
    created_at TEXT DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS site_knowledge (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    category TEXT NOT NULL,
    location_key TEXT NOT NULL,
    instructions TEXT NOT NULL
);
"""

# (id, display_name, rpg_class, skills)
HEROES = [
    ("hero_alex", "Alex (Volt Mage)", "Volt Mage", ["electrician", "general"]),
    ("hero_elena", "Elena (Network Ranger)", "Network Ranger", ["network_ops", "general"]),
    ("hero_marcus", "Marcus (Guild Notary)", "Guild Notary", ["authorized_signer", "general"]),
]

# (category, location_key, instructions)
SITE_KNOWLEDGE = [
    (
        "ELECTRICAL",
        "Panel C",
        "Panel C is the grey cabinet on the wall next to Packaging Line 2. "
        "Breakers are numbered top to bottom; breaker C4 feeds the Line 2 controller. "
        "A tripped breaker sits in the middle or OFF position: push it fully to OFF, "
        "then back to ON. If it trips again, stop and escalate.",
    ),
    (
        "NETWORK",
        "Server Room 2B",
        "Switch 4B is in Rack 1. Port 4 uses the blue Cat6 cable to the ERP sync server. "
        "Cable colors: blue = servers, yellow = office workstations, red = uplinks "
        "(do not unplug). Push the plug in until it clicks and check that the port LED "
        "turns green.",
    ),
    (
        "SIGNATURE",
        "Main Office",
        "The authorized signer desk is in the Main Office, first desk by the window. "
        "Incoming invoices wait in the red signature folder. Sign by hand with blue or "
        "black ink (no pencil, stamp or digital signature) and add the date.",
    ),
]


@contextmanager
def connect() -> Iterator[sqlite3.Connection]:
    """Open a connection, commit on success, roll back on error, always close."""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON")
    try:
        with conn:
            yield conn
    finally:
        conn.close()


def init_db() -> None:
    """Create tables and seed demo data. Safe to run on every startup."""
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    with connect() as conn:
        conn.execute("PRAGMA journal_mode=WAL")
        conn.executescript(SCHEMA)
        conn.executemany(
            "INSERT OR IGNORE INTO heroes (id, display_name, rpg_class, skills_json) "
            "VALUES (?, ?, ?, ?)",
            [(i, name, cls, json.dumps(skills)) for i, name, cls, skills in HEROES],
        )
        if conn.execute("SELECT COUNT(*) FROM site_knowledge").fetchone()[0] == 0:
            conn.executemany(
                "INSERT INTO site_knowledge (category, location_key, instructions) "
                "VALUES (?, ?, ?)",
                SITE_KNOWLEDGE,
            )


def list_heroes() -> list[dict]:
    with connect() as conn:
        rows = conn.execute("SELECT * FROM heroes ORDER BY display_name").fetchall()
    return [
        {
            "id": r["id"],
            "display_name": r["display_name"],
            "rpg_class": r["rpg_class"],
            "skills": json.loads(r["skills_json"]),
            "is_available": bool(r["is_available"]),
            "total_points": r["total_points"],
        }
        for r in rows
    ]


def insert_quest(quest: dict) -> None:
    # OR IGNORE keeps the node safe if LangGraph runs it again.
    with connect() as conn:
        conn.execute(
            "INSERT OR IGNORE INTO quests "
            "(id, source_system, raw_error, location_hint, bounty_points, status) "
            "VALUES (:quest_id, :source_system, :raw_error, :location_hint, "
            ":bounty_points, :status)",
            quest,
        )


def heroes_with_load() -> list[dict]:
    """All heroes plus their number of unresolved quests."""
    with connect() as conn:
        load = dict(
            conn.execute(
                "SELECT assigned_hero_id, COUNT(*) FROM quests "
                "WHERE status != 'RESOLVED' AND assigned_hero_id IS NOT NULL "
                "GROUP BY assigned_hero_id"
            ).fetchall()
        )
    return [{**h, "active_quests": load.get(h["id"], 0)} for h in list_heroes()]


def assign_quest(quest_id: str, fields: dict) -> None:
    with connect() as conn:
        conn.execute(
            "UPDATE quests SET error_category = :error_category, "
            "assigned_hero_id = :assigned_hero_id, quest_title = :quest_title, "
            "princess_message = :princess_message, "
            "verification_criteria = :verification_criteria, "
            "bounty_points = :bounty_points, status = :status WHERE id = :id",
            {**fields, "id": quest_id},
        )


def list_quests(hero_id: str | None = None, status: str | None = None) -> list[dict]:
    """Newest first. Quests that are not routed yet (NEW) are hidden unless asked for."""
    where, params = [], []
    if hero_id:
        where.append("assigned_hero_id = ?")
        params.append(hero_id)
    if status:
        where.append("status = ?")
        params.append(status)
    else:
        where.append("status != 'NEW'")
    with connect() as conn:
        rows = conn.execute(
            f"SELECT * FROM quests WHERE {' AND '.join(where)} "
            "ORDER BY created_at DESC, rowid DESC",
            params,
        ).fetchall()
    return [dict(r) for r in rows]


def get_messages(quest_id: str) -> list[dict]:
    with connect() as conn:
        rows = conn.execute(
            "SELECT * FROM quest_messages WHERE quest_id = ? ORDER BY id", (quest_id,)
        ).fetchall()
    return [dict(r) for r in rows]


def add_message(quest_id: str, sender: str, body: str, image_path: str | None = None) -> None:
    with connect() as conn:
        conn.execute(
            "INSERT INTO quest_messages (quest_id, sender, body, image_path) VALUES (?, ?, ?, ?)",
            (quest_id, sender, body, image_path),
        )


def award_points(quest_id: str, hero_id: str, points: int, reason: str, message: str) -> bool:
    """Credit the hero and resolve the quest in one transaction.

    Returns False if the quest was already paid out, so a re-run of the node
    (for example after a crash) cannot award twice.
    """
    with connect() as conn:
        paid = conn.execute(
            "SELECT 1 FROM points_ledger WHERE quest_id = ?", (quest_id,)
        ).fetchone()
        if paid:
            return False
        conn.execute(
            "INSERT INTO points_ledger (hero_id, quest_id, delta_points, reason) VALUES (?, ?, ?, ?)",
            (hero_id, quest_id, points, reason),
        )
        conn.execute(
            "UPDATE heroes SET total_points = total_points + ? WHERE id = ?", (points, hero_id)
        )
        conn.execute(
            "UPDATE quests SET status = 'RESOLVED', resolved_at = datetime('now') WHERE id = ?",
            (quest_id,),
        )
        conn.execute(
            "INSERT INTO quest_messages (quest_id, sender, body) VALUES (?, 'AI_PRINCESS', ?)",
            (quest_id, message),
        )
    return True


def points_for_quest(quest_id: str) -> int:
    with connect() as conn:
        row = conn.execute(
            "SELECT COALESCE(SUM(delta_points), 0) FROM points_ledger WHERE quest_id = ?",
            (quest_id,),
        ).fetchone()
    return row[0]


def set_proof_photo(quest_id: str, path: str) -> None:
    with connect() as conn:
        conn.execute("UPDATE quests SET proof_photo_path = ? WHERE id = ?", (path, quest_id))


def relevant_knowledge(category: str | None, location_hint: str | None) -> list[dict]:
    """Rows of the quest's category, plus rows whose place is named in the location hint.

    Without a known category (GENERAL) everything is returned; the table is small.
    """
    with connect() as conn:
        rows = [dict(r) for r in conn.execute("SELECT * FROM site_knowledge ORDER BY id")]
    if category in (None, "GENERAL"):
        return rows
    hint = (location_hint or "").lower()
    return [r for r in rows if r["category"] == category or r["location_key"].lower() in hint]


def set_quest_status(quest_id: str, status: str) -> None:
    with connect() as conn:
        conn.execute("UPDATE quests SET status = ? WHERE id = ?", (status, quest_id))


def get_quest(quest_id: str) -> dict | None:
    with connect() as conn:
        row = conn.execute("SELECT * FROM quests WHERE id = ?", (quest_id,)).fetchone()
    return dict(row) if row else None


def reset_demo() -> None:
    """Delete all quest data and set hero points back to 0."""
    with connect() as conn:
        # Child tables first because of the foreign keys.
        conn.execute("DELETE FROM points_ledger")
        conn.execute("DELETE FROM quest_messages")
        conn.execute("DELETE FROM quests")
        # LangGraph checkpoint tables belong to the deleted quests.
        conn.execute("DELETE FROM writes")
        conn.execute("DELETE FROM checkpoints")
        conn.execute("UPDATE heroes SET total_points = 0")


def ping() -> None:
    with connect() as conn:
        conn.execute("SELECT 1 FROM heroes LIMIT 1").fetchone()
