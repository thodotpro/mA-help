# mAIhelp

**mAIhelp** is a *human-as-a-service (HAAS) fallback* Proof of Concept (PoC). When an automated system or AI agent gets stuck on a physical-world problem (like a tripped circuit breaker, an unplugged Ethernet cable, or a missing wet-ink signature), it creates an RPG-style "Rescue Quest" in mAIhelp. A human staff member ("Hero") picks up the quest on their mobile app, chats with the stranded "AI Princess" for guidance, submits a photo to verify the fix, and earns **Experience Points (XP)**.

> **Project Status:** Slice 0 (Docker Compose & monorepo foundation) is complete. See the [GitHub Issues](https://github.com/thodotpro/mA-help/issues) for the remaining implementation slices (1–5).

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

Once Slices 1–5 are complete, the end-to-end flow works like this:

1. **An automated system hits a physical blocker** and sends an error to `POST /v1/quests` (or you trigger one with the demo script).
2. **AI classifies & assigns the quest:** `gemma4:e2b` categorizes the incident (`ELECTRICAL`, `NETWORK`, `SIGNATURE`, or `GENERAL`), writes an AI Princess distress call, and assigns the matching Hero (**Alex**, **Elena**, or **Marcus**).
3. **Hero picks up the quest on mobile:** Open the app, use the **Hero Switcher** at the top to select your character, and view incoming quests on the Quest Board.
4. **Ask questions if needed:** Open the quest chat to ask where a breaker panel or network rack is located — the AI Princess answers using local building knowledge.
5. **Submit a proof photo:** Tap **Submit Proof Photo**, take a picture (or pick a test image), and `gemma4:e2b` checks whether the issue is actually fixed.
6. **Earn Bonuspunkte:** Once verified, the quest is marked `RESOLVED` and points are added to the Hero's total.

---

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
