# Legal, Liability & EU AI Act Assessment

Assessment of **Copyright & Licensing**, **Liability**, and **EU AI Act** considerations for `mAIhelp`, based on `LICENSE`, `backend/requirements.txt`, `frontend/package.json`, and `maihelp_poc_prd_technical_specification.md`.

## Copyright & Licensing

- **Project License (`LICENSE`)**
  - `mAIhelp` is licensed under the **Apache License 2.0**.
  - Redistribution (source, Docker images, or Android APK) requires retaining copyright/attribution notices, marking modified files, and including any `NOTICE` file.
- **LLM Weights (`gemma4:e2b` via Ollama)**
  - Apache 2.0 applies only to the `mAIhelp` codebase, **not** to `gemma4:e2b` weights.
  - Model usage and redistribution are governed by the **Gemma Terms of Use**, which impose separate acceptable-use and redistribution conditions.
- **Third-Party Dependencies**
  - `backend/requirements.txt` and `frontend/package.json` include transitive OSS packages (MIT, Apache-2.0, BSD, etc.) requiring license notice compliance when bundled into mobile builds or container images.
- **Workplace & User-Generated Content**
  - Proof photos (`image_base64`) and `site_knowledge` can contain proprietary facility layouts, equipment serials, or identifiable staff, creating IP confidentiality and GDPR obligations if retained or reused for training.
- **Mitigations**
  - Generate an OSS license attribution / `NOTICE` file for backend and frontend dependencies.
  - Keep model weights external (pulled at deploy time) or verify Gemma Terms compliance before bundling.
  - Encrypt/expire proof photos and exclude workplace data from model training without explicit consent.

## Liability

- **Contractual Disclaimers vs. Statutory Law**
  - `LICENSE` (Sections 7 & 8) disclaims warranties and limits contributor liability, but does **not** override mandatory statutory liability (e.g., the revised EU Product Liability Directive covering software/AI, or national workplace health & safety laws) for an operator or employer.
- **Physical & Operational Harm**
  - `mAIhelp` directs human staff ("Heroes") to perform physical tasks—such as resetting circuit breakers (`Sicherung einschalten`), reconnecting network hardware, or executing wet-ink signatures (`Unterschrift`).
  - LLM hallucinations in `answer_question`, misrouting in `classify_and_assign`, or false-positive checks in `verify_fix` (where `external_verified` defaults to `True` if `callback_url` is omitted) can cause **personal injury, electrical hazards, system outages, or unauthorized legal commitments**.
- **Mitigations**
  - Require qualified-person sign-off and deterministic telemetry checks (`callback_url`) for safety-critical categories (e.g., `ELECTRICAL`, `SIGNATURE`).
  - Display clear operational safety warnings in the mobile UI and prohibit relying solely on vision LLM output for hazardous tasks.

## EU AI Act (Regulation (EU) 2024/1689)

- **Worker Management & Performance Evaluation (Annex III, Area 4 — Potential High-Risk)**
  - `mAIhelp` assigns quests to specific employees (`assigned_hero_id`), tracks resolution, and records `Bonuspunkte` in `points_ledger` and `heroes.total_points` (leaderboard).
  - Under **Annex III(4)(b)**, AI systems used for task allocation based on individual behavior/traits or monitoring/evaluating worker performance are classified as **High-Risk AI Systems**, triggering strict requirements (risk management, data governance, technical documentation, automatic logging, human oversight, accuracy/robustness testing, and CE conformity).
- **Critical Infrastructure (Annex III, Area 2 — Potential High-Risk)**
  - If deployed to manage physical faults in critical infrastructure (energy, water, transport, industrial control), it may qualify as a High-Risk safety/management component.
- **Transparency Obligations (Article 50)**
  - Employees interacting with the "AI Princess" (`princess_message`, `answer_question` chat) must be clearly informed that they are interacting with an AI system.
- **Prohibited Practices Guardrail (Article 5)**
  - Photo verification (`verify_fix`) and chat must not infer workplace emotions or biometric categories (prohibited under Art. 5(1)(f)).
- **Mitigations**
  - Keep `Bonuspunkte` strictly non-evaluative (never tied to HR, compensation, or disciplinary decisions) and use deterministic routing rules rather than AI-based worker scoring.
  - Add an explicit AI-interaction disclosure in the chat UI.
  - Exclude emotion/biometric analysis from all vision prompts and schemas.
