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
    total_points INTEGER DEFAULT 0,
    role TEXT NOT NULL DEFAULT 'hero',
    avatar TEXT NOT NULL DEFAULT '',
    nickname TEXT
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
    instructions TEXT NOT NULL,
    is_active INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS audit_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    actor_id TEXT NOT NULL,
    action TEXT NOT NULL,
    target TEXT NOT NULL,
    detail_json TEXT NOT NULL,
    created_at TEXT DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
"""

# Columns added after the first demo release; existing databases get them on startup.
MIGRATIONS = [
    ("heroes", "role", "TEXT NOT NULL DEFAULT 'hero'"),
    ("heroes", "avatar", "TEXT NOT NULL DEFAULT ''"),
    ("heroes", "nickname", "TEXT"),
    ("quests", "escalation_reason", "TEXT"),
    ("site_knowledge", "is_active", "INTEGER NOT NULL DEFAULT 1"),
]

DEFAULT_SETTINGS = {"leaderboard_mode": "anonymous"}  # off | anonymous | named
LEADERBOARD_MODES = ("off", "anonymous", "named")

# The RPG class follows from the most specific skill (PRD story 5).
CLASS_BY_SKILL = {
    "electrician": "Volt Mage",
    "network_ops": "Network Ranger",
    "authorized_signer": "Guild Notary",
}
ROLES = ("hero", "signer", "admin")


def rpg_class_for(skills: list[str]) -> str:
    return next((CLASS_BY_SKILL[s] for s in skills if s in CLASS_BY_SKILL), "Adventurer")

# (id, display_name, rpg_class, skills, role, avatar)
# The first three are the demo employees; "admin_dana" is the administrator.
HEROES = [
    ("hero_alex", "Alex (Volt Mage)", "Volt Mage", ["electrician", "general"], "hero", ""),
    ("hero_elena", "Elena (Network Ranger)", "Network Ranger", ["network_ops", "general"], "hero", ""),
    ("hero_marcus", "Marcus (Guild Notary)", "Guild Notary", ["authorized_signer", "general"], "signer", ""),
    ("admin_dana", "Dana (Admin)", "Guild Master", [], "admin", ""),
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
        for table, column, ddl in MIGRATIONS:
            have = {r["name"] for r in conn.execute(f"PRAGMA table_info({table})")}
            if column not in have:
                conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {ddl}")
        conn.executemany(
            "INSERT OR IGNORE INTO heroes "
            "(id, display_name, rpg_class, skills_json, role, avatar) VALUES (?, ?, ?, ?, ?, ?)",
            [(i, n, c, json.dumps(sk), r, a) for i, n, c, sk, r, a in HEROES],
        )
        # Databases from before roles existed: give the seeded accounts their role.
        conn.executemany(
            "UPDATE heroes SET role = ? WHERE id = ? AND role = 'hero'",
            [(r, i) for i, _, _, _, r, _ in HEROES if r != "hero"],
        )
        # Earlier demo versions used emoji avatars; pictures replaced them.
        conn.execute("UPDATE heroes SET avatar = '' WHERE avatar NOT LIKE 'data:image/%'")
        conn.executemany(
            "INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?)",
            list(DEFAULT_SETTINGS.items()),
        )
        if conn.execute("SELECT COUNT(*) FROM site_knowledge").fetchone()[0] == 0:
            conn.executemany(
                "INSERT INTO site_knowledge (category, location_key, instructions) "
                "VALUES (?, ?, ?)",
                SITE_KNOWLEDGE,
            )


def _hero_row(r: sqlite3.Row) -> dict:
    return {
        "id": r["id"],
        "display_name": r["display_name"],
        "rpg_class": r["rpg_class"],
        "skills": json.loads(r["skills_json"]),
        "is_available": bool(r["is_available"]),
        "total_points": r["total_points"],
        "role": r["role"],
        "avatar": r["avatar"],
        "nickname": r["nickname"],
    }


def list_heroes(include_admins: bool = False) -> list[dict]:
    """Everyone who can take quests; administrators only when asked for."""
    with connect() as conn:
        rows = conn.execute("SELECT * FROM heroes ORDER BY display_name").fetchall()
    return [_hero_row(r) for r in rows if include_admins or r["role"] != "admin"]


def get_user(user_id: str) -> dict | None:
    with connect() as conn:
        row = conn.execute("SELECT * FROM heroes WHERE id = ?", (user_id,)).fetchone()
    return _hero_row(row) if row else None


def update_user(user_id: str, fields: dict) -> None:
    """Update the given columns of a user. `skills` is stored as JSON."""
    fields = dict(fields)
    if "skills" in fields:
        fields["skills_json"] = json.dumps(fields.pop("skills"))
    if "is_available" in fields:
        fields["is_available"] = int(fields["is_available"])
    allowed = {"display_name", "rpg_class", "skills_json", "is_available", "role", "avatar", "nickname"}
    unknown = set(fields) - allowed
    if unknown:
        raise ValueError(f"cannot update {unknown}")
    if not fields:
        return
    with connect() as conn:
        conn.execute(
            f"UPDATE heroes SET {', '.join(f'{k} = :{k}' for k in fields)} WHERE id = :id",
            {**fields, "id": user_id},
        )


def create_user(user_id: str, display_name: str, skills: list[str], role: str) -> None:
    with connect() as conn:
        conn.execute(
            "INSERT INTO heroes (id, display_name, rpg_class, skills_json, role) "
            "VALUES (?, ?, ?, ?, ?)",
            (user_id, display_name, rpg_class_for(skills), json.dumps(skills), role),
        )


def audit(actor_id: str, action: str, target: str, detail: dict) -> None:
    with connect() as conn:
        conn.execute(
            "INSERT INTO audit_log (actor_id, action, target, detail_json) VALUES (?, ?, ?, ?)",
            (actor_id, action, target, json.dumps(detail, ensure_ascii=False)),
        )


def list_audit(limit: int = 100) -> list[dict]:
    with connect() as conn:
        rows = conn.execute(
            "SELECT * FROM audit_log ORDER BY id DESC LIMIT ?", (limit,)
        ).fetchall()
    return [{**dict(r), "detail": json.loads(r["detail_json"])} for r in rows]


def get_setting(key: str) -> str:
    with connect() as conn:
        row = conn.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
    return row["value"] if row else DEFAULT_SETTINGS[key]


def set_setting(key: str, value: str) -> None:
    with connect() as conn:
        conn.execute(
            "INSERT INTO settings (key, value) VALUES (?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            (key, value),
        )


def list_ledger(hero_id: str | None = None, limit: int = 100) -> list[dict]:
    where, params = ("WHERE l.hero_id = ?", [hero_id]) if hero_id else ("", [])
    with connect() as conn:
        rows = conn.execute(
            "SELECT l.*, q.quest_title, h.display_name AS hero_name FROM points_ledger l "
            "JOIN quests q ON q.id = l.quest_id JOIN heroes h ON h.id = l.hero_id "
            f"{where} ORDER BY l.id DESC LIMIT ?",
            [*params, limit],
        ).fetchall()
    return [dict(r) for r in rows]


def list_knowledge(include_inactive: bool = True) -> list[dict]:
    with connect() as conn:
        rows = conn.execute("SELECT * FROM site_knowledge ORDER BY id").fetchall()
    return [dict(r) for r in rows if include_inactive or r["is_active"]]


def add_knowledge(category: str, location_key: str, instructions: str) -> int:
    with connect() as conn:
        return conn.execute(
            "INSERT INTO site_knowledge (category, location_key, instructions) VALUES (?, ?, ?)",
            (category, location_key, instructions),
        ).lastrowid


def get_knowledge(entry_id: int) -> dict | None:
    with connect() as conn:
        row = conn.execute("SELECT * FROM site_knowledge WHERE id = ?", (entry_id,)).fetchone()
    return dict(row) if row else None


def update_knowledge(entry_id: int, fields: dict) -> None:
    allowed = {"category", "location_key", "instructions", "is_active"}
    if not fields or set(fields) - allowed:
        raise ValueError("nothing or unknown fields to update")
    fields = {k: int(v) if k == "is_active" else v for k, v in fields.items()}
    with connect() as conn:
        conn.execute(
            f"UPDATE site_knowledge SET {', '.join(f'{k} = :{k}' for k in fields)} WHERE id = :id",
            {**fields, "id": entry_id},
        )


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
    return [{**h, "active_quests": load.get(h["id"], 0)} for h in list_heroes()]  # no admins


def assign_quest(quest_id: str, fields: dict) -> None:
    with connect() as conn:
        conn.execute(
            "UPDATE quests SET error_category = :error_category, "
            "assigned_hero_id = :assigned_hero_id, quest_title = :quest_title, "
            "princess_message = :princess_message, "
            "verification_criteria = :verification_criteria, "
            "escalation_reason = :escalation_reason, "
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
        rows = [
            dict(r) for r in conn.execute("SELECT * FROM site_knowledge WHERE is_active = 1 ORDER BY id")
        ]
    if category in (None, "GENERAL"):
        return rows
    hint = (location_hint or "").lower()
    return [r for r in rows if r["category"] == category or r["location_key"].lower() in hint]


def set_quest_status(quest_id: str, status: str) -> None:
    with connect() as conn:
        conn.execute("UPDATE quests SET status = ? WHERE id = ?", (status, quest_id))


def set_quest_text(quest_id: str, text: dict) -> None:
    """Title, princess message and criteria arrive after the quest was routed."""
    with connect() as conn:
        conn.execute(
            "UPDATE quests SET quest_title = :quest_title, princess_message = :princess_message, "
            "verification_criteria = :verification_criteria WHERE id = :id",
            {**text, "id": quest_id},
        )


def set_assignment(quest_id: str, hero_id: str) -> None:
    with connect() as conn:
        conn.execute(
            "UPDATE quests SET assigned_hero_id = ?, status = 'WAITING_FOR_HERO', "
            "escalation_reason = NULL WHERE id = ?",
            (hero_id, quest_id),
        )


def count_open_quests(hero_id: str) -> int:
    with connect() as conn:
        return conn.execute(
            "SELECT COUNT(*) FROM quests WHERE assigned_hero_id = ? AND status != 'RESOLVED'",
            (hero_id,),
        ).fetchone()[0]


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
