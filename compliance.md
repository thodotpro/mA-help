# Compliance

Threat assessment covering the current Slice 0 scaffold (`backend/main.py`, `docker-compose.yml`, Capacitor/Android config) and the planned architecture in `maihelp_poc_prd_technical_specification.md`.

## OWASP

- **Prompt Injection (LLM01 — Direct, Indirect & Multimodal)**
  - *Indirect (`POST /v1/quests`):* Untrusted `raw_error`, `location_hint`, and `source_system` inputs are passed to `gemma4:e2b` in `classify_and_assign` and `answer_question`, risking routing manipulation, `bounty_points` inflation, or social engineering via `princess_message`.
  - *Direct (`POST /v1/quests/{id}/chat`):* Hero chat input is combined with `site_knowledge`, risking system-prompt override or facility data extraction.
  - *Multimodal (`POST /v1/quests/{id}/photo`):* Submitted `image_base64` payloads may contain embedded text instructions to bypass `verify_fix` and falsely mark hazards as `RESOLVED`.
  - *Mitigation:* Wrap untrusted inputs in clear delimiters, enforce strict Pydantic/JSON schema validation on LLM outputs, constrain `bounty_points` server-side, and require deterministic/telemetry checks (`callback_url`) for high-risk physical actions.

- **Broken Authentication & Authorization (API1 / API2 / Mobile M3)**
  - `X-Hero-Id` header allows trivial hero impersonation; `POST /v1/quests` and `POST /v1/demo/reset` are unauthenticated, enabling fake quest injection or full database wipe.
  - *Mitigation:* Replace `X-Hero-Id` with signed JWT/OIDC tokens, enforce role-based access control (RBAC) per hero/admin, and disable or protect `/v1/demo/reset` outside local dev mode.

- **Server-Side Request Forgery — SSRF (A10 / API7)**
  - `POST /v1/quests` accepts an arbitrary `callback_url` called by `verify_fix`, allowing attackers to probe internal services (e.g., `http://ollama:11434`) or internal networks.
  - *Mitigation:* Validate `callback_url` against an explicit domain/IP allowlist and block private/loopback/link-local address ranges.

- **Security Misconfiguration & Insecure Transport (A05 / Mobile M5)**
  - `backend/main.py`: `CORSMiddleware` sets `allow_origins=["*"]` with `allow_credentials=True`.
  - `frontend/capacitor.config.ts` & `AndroidManifest.xml`: `cleartext: true` (and planned `android:usesCleartextTraffic="true"`) exposes traffic to MitM; `android:allowBackup="true"` allows local app data extraction.
  - `docker-compose.yml` & `backend/Dockerfile`: Ollama port `11435:11434` is exposed to host without auth; containers run as `root` with `uvicorn --reload`.
  - *Mitigation:* Restrict CORS origins, enforce HTTPS/TLS in non-local builds, set `android:allowBackup="false"`, bind Ollama to internal Docker network only, and run production containers as non-root without `--reload`.

- **Unbounded Consumption / DoS & Unsafe File Handling (LLM10 / API4)**
  - No size/MIME/magic-byte limits or rate limiting on `image_base64` uploads or LLM endpoints (`classify_and_assign`, `answer_question`, `verify_fix`).
  - *Mitigation:* Enforce upload size caps, validate image headers/formats, and apply per-client rate limiting.

- **Physical Safety & Hallucination Risk (LLM06 / LLM09)**
  - Because quests direct humans to act on live electrical panels and network hardware, LLM hallucinations or false-positive verifications can cause physical harm or outages.
  - *Mitigation:* Include mandatory safety disclaimers, restrict high-risk categories to qualified heroes, and never rely solely on vision LLM output for safety-critical sign-off.

## NIS2

- **Unauthorized Access to Facility Knowledge (`site_knowledge`)**
  - Floor plans, server room rack labels, and fuse box locations are exposed without authentication or RBAC.
  - *Mitigation:* Enforce authentication, least-privilege access per hero role/location, and encrypt sensitive data at rest.

- **Lack of Audit Logging & Incident Monitoring**
  - No tamper-evident security audit log for quest triggers, `site_knowledge` access, or verification approvals.
  - *Mitigation:* Add structured audit logging (actor, timestamp, action, quest ID, outcome) and centralized log monitoring.

- **Supply Chain & Dependency Risks**
  - `docker-compose.yml` uses mutable `ollama/ollama:latest`; `backend/requirements.txt` uses open `>=` ranges; `gemma4:e2b` is pulled without digest pinning.
  - *Mitigation:* Pin container images by SHA256 digest, lock Python/Node dependencies (`pip-compile` / `package-lock.json`), and verify model digests.

- **Business Continuity & Availability**
  - Unauthenticated `/v1/demo/reset` and unthrottled local Ollama inference threaten operational availability.
  - *Mitigation:* Remove/gate reset endpoints, implement request queuing/timeouts, and maintain tested backups of SQLite databases.

## CRA

- **Secure by Default Violations**
  - Default configuration ships with wildcard CORS, cleartext HTTP, `android:allowBackup="true"`, `uvicorn --reload`, and no authentication.
  - *Mitigation:* Ship secure production defaults and isolate PoC/demo shortcuts behind an explicit development profile.

- **Attack Surface Minimization**
  - Host-exposed Ollama (`11435:11434`), FastAPI `/docs`, and unauthenticated demo routes widen the exposed surface.
  - *Mitigation:* Disable `/docs` in production, keep Ollama internal to the Docker network, and remove demo-only endpoints from release builds.

- **Data Confidentiality & Integrity**
  - Cleartext mobile transport and unauthenticated API calls fail to protect operational data and proof photos in transit and at rest.
  - *Mitigation:* Require TLS for all API communication and authenticate all state-changing and data-reading requests.

- **Vulnerability & SBOM Management**
  - No automated vulnerability scanning or SBOM generation is configured for Python, Node/Capacitor, Android/Gradle, or container images.
  - *Mitigation:* Integrate automated dependency/container scanning and SBOM generation (e.g., CycloneDX/SPDX) into CI.
