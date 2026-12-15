# PoC acceptance check

Covers PRD sections 7 and 8 (issue #15). Status of each item, how it was checked, and what
is still left for a person with the emulator and real props.

Checked on 2026-12-12 on a Mac with Docker Desktop (CPU only, 8 GB for Docker), model
`gemma4:e2b`. Re-run the automated part any time:

```bash
python3 scripts/acceptance.py                              # stack must be up
python3 scripts/acceptance.py --good-photo fixed-breaker.jpg   # also checks an approval
```

It clears all quests and points first.

## Results

| # | Item | Result | How it was checked |
| :-- | :--- | :--- | :--- |
| 1 | Android emulator connection (`adb reverse tcp:8000 tcp:8000` or `10.0.2.2`) | **Not tested** | No emulator was available. Config follows the PRD: `server.cleartext`, `android.allowMixedContent` in `capacitor.config.ts`, `usesCleartextTraffic` in the manifest (the manifest entry was missing and is added). Steps below. |
| 2 | Fully offline, no cloud calls | **Passed** | Backend and Ollama ran in a Docker network without internet (`internal: true`): the backend could not reach `example.com` or `1.1.1.1`, and all three scenarios still ran. The built frontend has no CDN or font requests. |
| 3 | Quest visible in under 6 s (including classification) | **Passed** (issue 34) | The quest is now routed in two steps: a short classification (category and confidence, about 1 s) puts the quest on the board; title, princess message and photo criteria follow 2-3 s later and the quest cannot be accepted before that. `scripts/acceptance.py --runs 4` (12 measurements, app polling every 1 s at a random point of its cycle): best 0.5 s, average 1.2 s, **worst 2.1 s** (before: 4.1-5.6 s, up to about 7 s in the worst case). The wording is complete after 2.6-5.2 s. The first request after Ollama was idle took 17.9 s because the model has to be loaded; Ollama now keeps it loaded (`OLLAMA_KEEP_ALIVE=-1`) and the backend loads it at startup: the first quest after a restart was visible after 1.1 s. |
| 4 | Backend restart mid-quest | **Passed** | `docker compose restart backend` after the quest was created: the quest is still `WAITING_FOR_HERO`, the claim resumes the workflow and gives `IN_PROGRESS`. |
| 5 | Photo check: valid vs invalid | **Partly** | Invalid: blank, black, noise and unrelated photos are rejected with a specific reply (flat pictures are caught before the model). Valid: a real scan with a hand-written signature was approved for a signature task. **No real photo of a switched-on breaker or a plugged cable was available**, so approving those is not shown. Please run the script with `--good-photo`. |
| 6 | AVD camera (`Webcam0` / `VirtualScene`) | **Not tested** | Needs the emulator. The app uses `CameraSource.Prompt` (camera or gallery). |
| 7 | All 3 scenarios, full demo | **Partly** | Automated: routing and points for all three (Alex 150, Elena 100, Marcus 75). Not automated: the live part with the emulator and real photos. |

## Things to know

- **Photo check speed:** on the CPU a new photo takes about 10-20 s (image analysis plus judging);
  the PRD hopes for under 3 s. Images are scaled to 512 px on the server
  (`MAIHELP_VISION_MAX_WIDTH`). With a GPU (`docker-compose.gpu.yml`) it should be much faster
  (not tested).
- **Photo check design:** the vision model describes the photo *without* knowing the task; a
  second text-only step compares that description with the task. When the model knew the
  task, it "saw" the required thing in blank, black and noise images and approved them.
- **Points** are fixed per category (150 / 100 / 75 / 50) so the demo matches the PRD table.
- The texts in `site_knowledge` are invented demo content; replace them with your real site.

## Manual checklist for the live demo

Before:
- [ ] `docker compose up -d` and `docker compose exec ollama ollama pull gemma4:e2b` (once)
- [ ] `docker compose exec backend python simulate_incident.py --scenario breaker --reset --no-track`
      once to warm the model (or let the script warm it)
- [ ] `adb reverse tcp:8000 tcp:8000`, app built with `npm run build && npx cap sync android`
- [ ] AVD back camera on `Webcam0` or `VirtualScene`; 3 backup JPEGs in the emulator gallery
- [ ] Reset right before starting: `curl -X POST localhost:8000/v1/demo/reset`

Scenarios (PRD section 7):
- [ ] **Breaker:** `simulate_incident.py --scenario breaker` -> Alex, 150 pts. Switch the
      app to Alex, ask in chat where the panel is, send a photo of an ON breaker.
      Restart the backend (`docker compose restart backend`) before sending the photo.
- [ ] **Cable:** `--scenario cable` -> Elena, 100 pts. Ask which cable is Port 4, then send a
      photo of a plugged-in cable.
- [ ] **Signature:** `--scenario signature` -> Marcus, 75 pts. Send a photo of a blank
      sticky note (must be rejected), then of a signed one (must pass).
