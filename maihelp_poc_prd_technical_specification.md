# `mAIhelp` — Proof of Concept (PoC) Product Requirements & Technical Specification

**Version:** 0.1 (PoC)  
**Target Environment:** Single Developer Workstation (Laptop) + Android Studio Emulator  
**Core Stack:** Capacitor (Mobile UI), LangGraph (Stateful Workflow Engine), SQLite (App DB & Checkpointer), Ollama + `gemma4:e2b` (Local Reasoning & Vision LLM)

---

## Table of Contents

1. [Product Overview & PoC Goals](#1-product-overview--poc-goals)
2. [System Architecture](#2-system-architecture)
3. [LangGraph Workflow Specification](#3-langgraph-workflow-specification)
4. [Data Model (SQLite)](#4-data-model-sqlite)
5. [API Contract](#5-api-contract)
6. [Frontend Requirements (Capacitor + Android Emulator)](#6-frontend-requirements-capacitor--android-emulator)
7. [Demo Scenarios & Acceptance Tests](#7-demo-scenarios--acceptance-tests)
8. [Pre-Demo Environment Checklist](#8-pre-demo-environment-checklist)

---

## 1. Product Overview & PoC Goals

### 1.1 Problem & Concept
Automated enterprise systems and AI agents routinely stall when encountering minor physical-world failures—such as a tripped circuit breaker (`Sicherung einschalten`), an unplugged network cable (`Kabel checken (Ethernet)`), or a required wet-ink signature (`Unterschrift`).

**`mAIhelp`** acts as a "human-in-the-physical-world fallback API." When an automated process encounters a physical blocker, it calls the `mAIhelp API`, which classifies the issue, routes it to qualified staff, guides the human via chat, verifies the physical fix via photo and/or telemetry, and rewards completion with `Bonuspunkte`. To keep operational interruptions fast and engaging, the mobile app frames each incident as a short RPG quest where the human "Hero" rescues a stranded "AI Princess."

### 1.2 PoC Objectives & Success Criteria
The PoC must demonstrate the complete end-to-end rescue loop live on one screen (Android Studio Emulator alongside the LangGraph workflow visualizer) without requiring cloud APIs, external push infrastructure, or physical mobile hardware:

* **End-to-End Latency:** Quest creation to visibility on the Android Emulator in **< 6 seconds** (including local `gemma4:e2b` routing).
* **Stateful Pause & Resume:** A running LangGraph workflow pauses cleanly after hero assignment, survives a backend server restart via SQLite checkpointing, and resumes upon hero input.
* **Multimodal Verification:** `gemma4:e2b` reliably distinguishes between an invalid proof photo (e.g., blank paper or unplugged cable) and a valid fix photo during a live demo.
* **Zero External Cloud Dependency:** All LLM inference, database storage, and image processing run 100% locally on the demo machine.

### 1.3 Scope Boundaries

| In Scope (PoC) | Out of Scope (Deferred to MVP/Prod) |
| :--- | :--- |
| REST `mAIhelp API` to ingest physical errors and return quest status | Real SSO / OAuth2 authentication (use a 1-tap "Hero Switcher" in UI) |
| 5-node LangGraph workflow with SQLite checkpointing and human `interrupt()` | FCM / APNs push notifications (use 2-second polling + in-app alert audio) |
| Local `gemma4:e2b` via Ollama for classification, chat Q&A, and photo verification | External S3/MinIO object storage (store photos as local files or Base64) |
| Capacitor mobile app running on Android Studio Emulator (`Webcam0` / gallery) | Multi-tenant billing, real HR/ERP calendar sync, Bluetooth proximity beacons |
| Live trigger script (simulated CLI/UI trigger + optional USB/Ethernet watcher) | Dynamic SLA escalation timers via Redis/BullMQ |

---

## 2. System Architecture

All services run locally on the host machine. The Android Studio Emulator communicates with the host API over the emulator's loopback alias (`10.0.2.2`) or via `adb reverse`.

```text
+---------------------------+        HTTP (REST)        +-----------------------------------+
|  External System / Demo   | ------------------------> |   Backend API (FastAPI / Hono)    |
|  Trigger (CLI / USB Watch)| <------ Callback/Poll --- |                                   |
+---------------------------+                           |  +-----------------------------+  |
                                                        |  |   LangGraph StateGraph      |  |
+---------------------------+     HTTP (2s Polling      |  |  - classify_and_assign      |  |
|  Android Studio Emulator  |     + Action POSTs)       |  |  - await_hero_action [INT]  |  |
|  (Capacitor Web/Native)   | <-----------------------> |  |  - answer_question          |  |
|  - Quest Board & Chat     |                           |  |  - verify_fix               |  |
|  - @capacitor/camera      |                           |  |  - award_points             |  |
+---------------------------+                           |  +------+---------------+------+  |
                                                        +---------|---------------|---------+
                                                                  |               |
                                                 Checkpoints &    v               v  Local HTTP
                                                 App Read-Model  +--------+   +-------------+
                                                                 | SQLite |   |   Ollama    |
                                                                 | (WAL)  |   | gemma4:e2b  |
                                                                 +--------+   +-------------+
```

### Component Stack

| Layer | Technology | Role in PoC |
| :--- | :--- | :--- |
| **Frontend** | Vite + React/Vue + **Capacitor 8** + `@capacitor/camera` | Cross-platform hero mobile app showcased inside Android Studio Emulator. |
| **API Server** | **FastAPI** (Python) *or* **Fastify/Hono** (TypeScript) | Exposes `mAIhelp API` and Capacitor endpoints; invokes and resumes LangGraph threads. |
| **Workflow Engine** | **LangGraph** (`langgraph` / `@langchain/langgraph`) | Orchestrates classification, `interrupt()` pauses, chat loops, and verification retries. |
| **Persistence** | **SQLite** (WAL mode) + `SqliteSaver` | Stores LangGraph checkpoints (`checkpoints.sqlite`) and application tables (`maihelp.sqlite`). |
| **Local AI Runtime** | **Ollama** serving **`gemma4:e2b`** | Structured JSON routing, contextual Q&A chat, and multimodal image verification. |
| **Demo Visualizer** | **LangGraph Studio / `langgraph dev`** (optional) | Visualizes live node transitions side-by-side with the emulator during stakeholder pitches. |

---

## 3. LangGraph Workflow Specification

Each incoming quest creates a unique LangGraph `thread_id` (matching `quest.id`). The graph mirrors the core operational loop: ingest, classify, assign, clarify, verify, and reward.

### 3.1 Graph State Schema (`QuestState`)

```python
from typing import Annotated, Literal, Optional, TypedDict
from langgraph.graph.message import add_messages

class QuestState(TypedDict):
    quest_id: str
    raw_error: str                    # Input from external AI system
    source_system: str                # e.g., "Warehouse-ERP", "Office-NetMonitor"
    location_hint: str                # e.g., "Server Room 2B, Rack 1"
    callback_url: Optional[str]       # Optional webhook for external verification

    # Classification & Assignment
    error_category: Optional[str]     # "ELECTRICAL" | "NETWORK" | "SIGNATURE" | "GENERAL"
    required_skill: Optional[str]     # Matches heroes.skills_json
    assigned_hero_id: Optional[str]
    quest_title: Optional[str]        # Gamified title
    princess_message: Optional[str]   # Dramatic AI distress call
    verification_criteria: Optional[str]
    bounty_points: int                # e.g., 50, 100, 150
    routing_confidence: float

    # Interactive Loop (Chat & Photo)
    chat_history: Annotated[list[dict], add_messages]
    pending_action: Optional[dict]    # Payload injected via Command(resume=...)
    latest_photo_b64: Optional[str]

    # Verification & Resolution
    photo_verified: bool
    external_verified: bool
    verification_feedback: Optional[str]
    status: Literal[
        "NEW", "ASSIGNED", "WAITING_FOR_HERO",
        "VERIFYING", "RESOLVED", "NEEDS_RETRY", "ESCALATED"
    ]
```

### 3.2 Node Definitions & Edge Transitions

1. **`classify_and_assign` (`Fehler Klassifizieren` / `Zuständigkeit prüfen` / `Personal zuordnen`)**
   * **Logic:** Calls `gemma4:e2b` with strict JSON schema output to determine `error_category`, `required_skill`, `bounty_points`, `quest_title`, `princess_message`, `verification_criteria`, and `routing_confidence`.
   * **Deterministic Routing Rule:** Queries SQLite `heroes` where `is_available = 1` and `skills_json` contains `required_skill`. Selects the eligible hero with the lowest active quest count (falling back to the default generalist hero if confidence `< 0.6` or no specialist is available).
   * **DB Sync:** Inserts/updates the `quests` read-model table with assignment and status `WAITING_FOR_HERO`.
   * **Next Edge:** Always routes to `await_hero_action`.

2. **`await_hero_action` (Human-in-the-Loop Pause)**
   * **Logic:** Executes LangGraph's `interrupt({"quest_id": state["quest_id"], "status": "WAITING_FOR_HERO"})`. Execution freezes and persists state to `checkpoints.sqlite`.
   * **Resume Trigger:** Backend API calls `graph.invoke(Command(resume=payload), config={"configurable": {"thread_id": quest_id}})` when the hero submits a chat message or proof photo from the Capacitor app.
   * **Conditional Edges:**
     * If `payload["type"] == "question"` -> route to `answer_question`.
     * If `payload["type"] == "photo"` -> route to `verify_fix`.

3. **`answer_question` (`Rückfragen?` / `Chat`)**
   * **Logic:** Fetches relevant rows from SQLite `site_knowledge` (floor plans, cabinet labels, fuse box locations). Prompts `gemma4:e2b` in the AI Princess persona with `raw_error`, `site_knowledge`, and `chat_history` to give a concise, actionable answer.
   * **DB Sync:** Appends both the hero's question and the AI's reply to `quest_messages`.
   * **Next Edge:** Loops directly back to `await_hero_action`.

4. **`verify_fix` (`Foto?` + `Behoben?`)**
   * **Logic:**
     * **Step A (Vision Check):** Sends `latest_photo_b64`, `raw_error`, and `verification_criteria` to `gemma4:e2b` (multimodal) with strict JSON output.
     * **Step B (Optional System Check):** If `callback_url` is set (e.g., the live USB/Ethernet watcher), sends an HTTP GET/POST to confirm the hardware telemetry returned to healthy (`Behoben?`). If no `callback_url` is provided, defaults `external_verified = True`.
   * **Conditional Edges:**
     * If `photo_verified == True` AND `external_verified == True` -> route to `award_points`.
     * Otherwise -> append `princess_reply` (explaining what is still wrong or asking for a clearer photo) to `chat_history` and `quest_messages`, set status `NEEDS_RETRY`, and loop back to `await_hero_action`.

5. **`award_points` (`Bonuspunkte`)**
   * **Logic:** Inserts an immutable credit record into SQLite `points_ledger` for `assigned_hero_id` (`+bounty_points`), updates `heroes.total_points`, marks `quests.status = 'RESOLVED'`, and appends a celebratory completion message to `quest_messages`.
   * **Next Edge:** `END`.

### 3.3 `gemma4:e2b` Structured Output Schemas

#### Schema 1: Classification & Briefing (`classify_and_assign`)
```json
{
  "type": "object",
  "properties": {
    "error_category": { "type": "string", "enum": ["ELECTRICAL", "NETWORK", "SIGNATURE", "GENERAL"] },
    "required_skill": { "type": "string", "enum": ["electrician", "network_ops", "authorized_signer", "general"] },
    "bounty_points": { "type": "integer", "minimum": 25, "maximum": 250 },
    "quest_title": { "type": "string", "maxLength": 60 },
    "princess_message": { "type": "string", "maxLength": 240 },
    "verification_criteria": { "type": "string", "maxLength": 160 },
    "confidence": { "type": "number", "minimum": 0, "maximum": 1 }
  },
  "required": [
    "error_category",
    "required_skill",
    "bounty_points",
    "quest_title",
    "princess_message",
    "verification_criteria",
    "confidence"
  ]
}
```

#### Schema 2: Multimodal Proof Check (`verify_fix`)
```json
{
  "type": "object",
  "properties": {
    "passed": { "type": "boolean" },
    "observed_details": { "type": "string", "maxLength": 160 },
    "princess_reply": { "type": "string", "maxLength": 200 }
  },
  "required": ["passed", "observed_details", "princess_reply"]
}
```

---

## 4. Data Model (SQLite)

Enable Write-Ahead Logging (`PRAGMA journal_mode=WAL;`) on startup to allow concurrent reads from the Capacitor polling loop while LangGraph writes checkpoints. Keep LangGraph's internal checkpointer in `checkpoints.sqlite` and the application read-model in `maihelp.sqlite`.

```sql
-- 1. Pre-seeded Heroes (Staff Profiles)
CREATE TABLE heroes (
    id TEXT PRIMARY KEY,              -- e.g., "hero_elena"
    display_name TEXT NOT NULL,       -- e.g., "Elena (Network Ranger)"
    rpg_class TEXT NOT NULL,          -- e.g., "Network Ranger", "Volt Mage", "Guild Notary"
    skills_json TEXT NOT NULL,        -- JSON array: '["network_ops", "general"]'
    is_available INTEGER DEFAULT 1,
    total_points INTEGER DEFAULT 0
);

-- 2. Quests Read-Model (Synced from LangGraph State for fast UI polling)
CREATE TABLE quests (
    id TEXT PRIMARY KEY,              -- Also serves as LangGraph thread_id
    source_system TEXT NOT NULL,
    raw_error TEXT NOT NULL,
    location_hint TEXT,
    error_category TEXT,
    assigned_hero_id TEXT REFERENCES heroes(id),
    quest_title TEXT,
    princess_message TEXT,
    verification_criteria TEXT,
    bounty_points INTEGER DEFAULT 50,
    status TEXT NOT NULL,             -- WAITING_FOR_HERO | NEEDS_RETRY | RESOLVED
    proof_photo_path TEXT,
    created_at TEXT DEFAULT (datetime('now')),
    resolved_at TEXT
);

-- 3. Chat History (Rückfragen? & AI Princess Replies)
CREATE TABLE quest_messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    quest_id TEXT NOT NULL REFERENCES quests(id),
    sender TEXT NOT NULL,             -- 'AI_PRINCESS' | 'HERO' | 'SYSTEM'
    body TEXT NOT NULL,
    image_path TEXT,
    created_at TEXT DEFAULT (datetime('now'))
);

-- 4. Immutable Points Ledger (Bonuspunkte)
CREATE TABLE points_ledger (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    hero_id TEXT NOT NULL REFERENCES heroes(id),
    quest_id TEXT NOT NULL REFERENCES quests(id),
    delta_points INTEGER NOT NULL,
    reason TEXT NOT NULL,
    created_at TEXT DEFAULT (datetime('now'))
);

-- 5. Local Building / Hardware Knowledge (Injected into Chat Prompt)
CREATE TABLE site_knowledge (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    category TEXT NOT NULL,           -- ELECTRICAL | NETWORK | SIGNATURE
    location_key TEXT NOT NULL,       -- e.g., "Server Room 2B"
    instructions TEXT NOT NULL        -- e.g., "Rack 1 Port 4 uses the blue Cat6 cable..."
);
```

### Default Seed Data (3 Demo Heroes)
* **Alex (`Volt Mage`)** — Skills: `["electrician", "general"]`
* **Elena (`Network Ranger`)** — Skills: `["network_ops", "general"]`
* **Marcus (`Guild Notary`)** — Skills: `["authorized_signer", "general"]`

---

## 5. API Contract

All responses return JSON. The Capacitor app authenticates implicitly in PoC mode via an `X-Hero-Id` header set by the UI's Hero Switcher.

| Endpoint | Caller | Behavior |
| :--- | :--- | :--- |
| **`POST /v1/quests`** | External AI / Demo Script | Ingests `{ source_system, raw_error, location_hint, callback_url? }`. Starts a new LangGraph execution (`thread_id = uuid`) up to `interrupt()`. Returns `201 Created` with quest details and assigned hero. |
| **`GET /v1/quests?hero_id=...`** | Capacitor App (2s poll) | Returns open and recently resolved quests for the selected hero (or all quests in "All Heroes" view), plus the hero's current `total_points`. |
| **`GET /v1/quests/{id}`** | Capacitor App / External AI | Returns full quest details, current status, and chronological `quest_messages`. |
| **`POST /v1/quests/{id}/chat`** | Capacitor App | Accepts `{ message: string }`. Resumes LangGraph with `{ type: "question", text }`. Returns updated `quest_messages` including `gemma4:e2b`'s reply. |
| **`POST /v1/quests/{id}/photo`** | Capacitor App | Accepts `{ image_base64: string, note?: string }`. Saves image locally, resumes LangGraph with `{ type: "photo", base64 }`. Returns `{ verified: bool, status, princess_reply, points_awarded }`. |
| **`GET /v1/heroes`** | Capacitor App | Returns all seeded heroes, their RPG classes, skills, and leaderboard `total_points`. |
| **`POST /v1/demo/reset`** | Presenter Utility | Clears `quests`, `quest_messages`, `points_ledger`, and resets hero points to 0 between live pitches. |

---

## 6. Frontend Requirements (Capacitor + Android Emulator)

### 6.1 Core Mobile Screens
1. **Hero Switcher & Quest Board (Home):**
   * Top bar displaying active Hero avatar, RPG class badge, `Bonuspunkte` counter, and a quick dropdown to switch between the 3 seeded heroes during the demo.
   * Active Quest Cards showing urgency/bounty badge, location hint, and the AI Princess's distress preview.
   * Plays a subtle chime whenever polling detects a newly assigned quest ID.
2. **Active Quest Detail & `Chat` View:**
   * Displays the quest brief, location hint, and expected fix criteria.
   * Conversational chat stream for `Rückfragen?` where the hero can type a question and receive immediate guidance from `gemma4:e2b`.
   * Sticky bottom CTA: **"Submit Proof Photo (`Foto?`)"**.
3. **Camera Verification Flow:**
   * Invokes `@capacitor/camera` with `source: CameraSource.Prompt` (allowing live camera capture OR gallery selection as a presentation fallback) and `resultType: CameraResultType.Base64`, compressed to max width `1024px` (JPEG quality `75`) to keep local `gemma4:e2b` vision inference under 3 seconds.
   * Shows a loading state ("AI Princess is inspecting your fix...") while `verify_fix` executes.
4. **Resolution & Reward Feedback:**
   * **On Fail:** Shows the AI Princess's playful rejection reason in chat (e.g., *"That paper looks blank—I need a real signature!"*) and re-enables the camera button.
   * **On Pass:** Displays a victory modal with animated `+100 Bonuspunkte` award and updates the leaderboard.

### 6.2 Android Studio Emulator Configuration
* **Networking:** Run `adb reverse tcp:8000 tcp:8000` (or configure API base URL to `http://10.0.2.2:8000`). Set `server: { cleartext: true }` in `capacitor.config.ts` and `android:usesCleartextTraffic="true"` in `AndroidManifest.xml` for local PoC HTTP calls.
* **Camera Passthrough:** Configure the AVD Back Camera to **`Webcam0`** (for holding up physical props like an Ethernet cable or signed sticky note in front of the laptop) OR **`VirtualScene`** with pre-loaded test images. Pre-drop 3 backup JPEG photos into the emulator's Photos gallery before presenting.

---

## 7. Demo Scenarios & Acceptance Tests

| Scenario | Trigger Payload (`POST /v1/quests`) | Expected Routing | Live Demo Action | Pass Condition |
| :--- | :--- | :--- | :--- | :--- |
| **1. Unplugged Cable** (`Kabel checken`) | `"Ethernet link down on Switch 4B, Port 4. ERP sync stalled."` | Assigned to **Elena (`Network Ranger`)**, `100 pts` | Ask in chat: *"Which color cable is Port 4?"* -> Hold plugged-in Ethernet cable to webcam (or use live USB/Ethernet watcher). | `gemma4:e2b` answers from `site_knowledge`, approves photo, confirms link is back up, awards `+100 pts`. |
| **2. Rejection & Retry** (`Unterschrift`) | `"Invoice #9041 requires physical wet-ink signature from authorized officer."` | Assigned to **Marcus (`Guild Notary`)**, `75 pts` | First submit a photo of a **blank** sticky note -> then sign it with a marker and submit again. | First photo fails (`NEEDS_RETRY`) with specific feedback; second photo passes (`RESOLVED`) and awards `+75 pts`. |
| **3. Breaker Reset** (`Sicherung einschalten`) | `"Power lost on Packaging Line 2 controller. Possible tripped breaker in Panel C."` | Assigned to **Alex (`Volt Mage`)**, `150 pts` | Submit photo of an ON breaker switch (via `VirtualScene` or gallery) after restarting the backend mid-quest. | Proves SQLite checkpoint persistence across restarts; workflow resumes cleanly and awards `+150 pts`. |

---

## 8. Pre-Demo Environment Checklist

* [ ] Start Ollama with extended keep-alive to prevent cold-start latency during the pitch:
  ```bash
  OLLAMA_KEEP_ALIVE=60m ollama serve
  ```
* [ ] Pull and warm up the model once before presenting:
  ```bash
  ollama pull gemma4:e2b
  ollama run gemma4:e2b "Ready?"
  ```
* [ ] Bind emulator port forwarding if using `localhost` in Capacitor:
  ```bash
  adb reverse tcp:8000 tcp:8000
  ```
* [ ] Verify AVD Back Camera (`Webcam0` or `VirtualScene`) and confirm backup test photos exist in the emulator gallery.
* [ ] Hit `POST /v1/demo/reset` right before starting the walkthrough.