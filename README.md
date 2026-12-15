# mAIhelp

**mAIhelp** is a *human-as-a-service (HAAS) fallback* Proof of Concept (PoC). When an automated system or AI agent gets stuck on a physical-world problem (like a tripped circuit breaker, an unplugged Ethernet cable, or a missing wet-ink signature), it creates an RPG-style "Rescue Quest" in mAIhelp. A human staff member ("Hero") picks up the quest on their mobile app, chats with the stranded "AI Princess" for guidance, submits a photo to verify the fix, and earns **Experience Points (XP)**.

> **Project Status:** All slices (0–5) are implemented. What was and was not checked is listed in [docs/ACCEPTANCE.md](docs/ACCEPTANCE.md). Not yet tried: the Android emulator and the camera.

---

## Prerequisites

- **Docker** & **Docker Compose** (v2+)
- **NVIDIA Container Toolkit** *(optional — for GPU-accelerated Ollama inference; CPU works out of the box)*
- **Android Studio** *(optional — for running the Capacitor app in an Android Emulator)*

---

## Quick Start

1. **Clone the repository and configure environment variables** (defaults work out of the box):
   ```bash
   cp .env.example .env
   ```

2. **Start the stack** (Backend, Frontend, and Ollama):
   - **CPU (default — works on any machine):**
     ```bash
     docker compose up -d --build
     ```
   - **With NVIDIA GPU acceleration (faster inference for live demos):**
     ```bash
     docker compose -f docker-compose.yml -f docker-compose.gpu.yml up -d --build
     ```

3. **Pull the local AI model** (`gemma4:e2b`) into the Ollama container (one-time download):
   ```bash
   docker compose exec ollama ollama pull gemma4:e2b
   ```

4. **Verify everything is running:**
   - **Frontend (Hero App):** [http://localhost:5173](http://localhost:5173)
   - **Backend Health Check:** [http://localhost:8000/v1/health](http://localhost:8000/v1/health)
   - **FastAPI Interactive Docs:** [http://localhost:8000/docs](http://localhost:8000/docs)
   - **Ollama API (host-mapped port):** [http://localhost:11435/api/tags](http://localhost:11435/api/tags)

> **Note on Ollama port:** Port `11435` is used on the host in `.env` so it doesn't conflict if you already run Ollama locally on `11434`. Inside Docker, the backend talks to Ollama directly at `http://ollama:11434`.

---

## How the Application Works

The end-to-end flow works like this:

1. **An automated system hits a physical blocker** and sends an error to `POST /v1/quests` (or you trigger one with the demo script).
2. **AI classifies & assigns the quest:** `gemma4:e2b` categorizes the incident (`ELECTRICAL`, `NETWORK`, `SIGNATURE`, or `GENERAL`), writes an AI Princess distress call, and assigns the matching Hero (**Alex**, **Elena**, or **Marcus**).
3. **Hero picks up the quest on mobile:** Sign in (demo accounts: Alex, Elena, Marcus). Each person sees only their own quests on the Quest Board.
4. **Ask questions if needed:** Open the quest chat to ask where a breaker panel or network rack is located — the AI Princess answers using local building knowledge.
5. **Submit a proof photo:** Tap **Submit Proof Photo**, take a picture (or pick a test image), and `gemma4:e2b` checks whether the issue is actually fixed.
6. **Earn Bonuspunkte:** Once verified, the quest is marked `RESOLVED` and points are added to the Hero's total.

---

## Roles and sign-in (demo)

The sign-in screen offers demo accounts in place of the company SSO (OpenID Connect). The server hands out a signed, 8-hour token and checks the role on every request:

| Account | Role | Can do |
|---|---|---|
| Alex, Elena | employee (`hero`) | own quests, chat, photo, points account, ranking, profile (avatar, display name, on/off duty) |
| Marcus | employee with signing authority (`signer`) | same as above |
| Dana | `admin` | `/admin`: all quests, assign skills and roles, add employees, site knowledge, ranking mode (off / anonymous / named), points ledger, audit log, trigger demo incidents |

Skills and roles can only be changed by an admin; the RPG class follows from the skills. All admin changes are written to the audit log. Environment variables: `MAIHELP_DEMO_MODE` (default `1`; `0` disables the demo login and makes the demo reset admin-only), `MAIHELP_SYSTEM_API_KEY` (if set, connected systems must send it as `X-API-Key` to `POST /v1/quests`), `MAIHELP_AUTH_SECRET` (token signing key, change it outside the demo).

**Routing rule:** a quest only goes to an available person who has the required skill (for example only authorized signers get signature quests). If nobody qualifies, or the AI is unsure, the quest is *escalated*: admins see it under "Needs your attention", most urgent first, and pick a qualified person. It is also routed automatically when a qualified person becomes available.

## Live demo trigger

The backend loads the model at startup and Ollama keeps it loaded (`OLLAMA_KEEP_ALIVE=-1`), so the first quest is not slow. `scripts/acceptance.py --runs 10` measures how long until a quest is visible (30 runs).

`simulate_incident.py` creates one of the three demo incidents, warms up the model first, and follows the quest in the terminal:

```bash
docker compose exec backend python simulate_incident.py --scenario breaker    # Alex, 150 pts
docker compose exec backend python simulate_incident.py --scenario cable      # Elena, 100 pts
docker compose exec backend python simulate_incident.py --scenario signature  # Marcus, 75 pts
docker compose exec backend python simulate_incident.py --scenario all --reset
```

Use `--reset` to clear old quests and points, `--no-warmup` to skip the model warm-up, `--countdown 0` for no countdown.

## Acceptance check

With the stack running, `python3 scripts/acceptance.py` checks health, routing, how fast a quest shows up, a backend restart in the middle of a quest, and photo rejection. See [docs/ACCEPTANCE.md](docs/ACCEPTANCE.md) for the results and the manual checklist for the demo.

## Running on the Android Emulator

1. Build the web assets and sync them to the Android project:
   ```bash
   cd frontend
   npm run build
   npx cap sync android
   npx cap open android
   ```
2. Forward the backend port from your host to the emulator:
   ```bash
   adb reverse tcp:8000 tcp:8000
   ```
   *(Alternatively, configure the app to reach the host at `http://10.0.2.2:8000`.)*
3. In Android Studio's AVD settings, set the Back Camera to **Webcam0** (for live props) or **VirtualScene** (for test images).

---

## Useful Docker Commands

| Action | Command |
| :--- | :--- |
| View live logs | `docker compose logs -f` |
| Restart backend (e.g., to test SQLite checkpoint recovery) | `docker compose restart backend` |
| Stop all services | `docker compose down` |
| Wipe database & uploads volume (fresh start) | `docker compose down -v` |
