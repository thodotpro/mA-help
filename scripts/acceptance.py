#!/usr/bin/env python3
"""Automated part of the PoC acceptance check (PRD sections 7 and 8).

Run on the host while the stack is up:

    python3 scripts/acceptance.py
    python3 scripts/acceptance.py --good-photo path/to/fixed-breaker.jpg
    python3 scripts/acceptance.py --runs 10   # 30 measurements of the time until a quest is visible

It clears all quests and points first. What it cannot do (Android emulator,
camera, looking at the screen) is listed in docs/ACCEPTANCE.md.
"""

import argparse
import base64
import json
import random
import shlex
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request

# 64x64 white JPEG: a "blank photo" that must be rejected.
BLANK_JPEG = "/9j/4AAQSkZJRgABAQAAAQABAAD/2wBDABALDA4MChAODQ4SERATGCgaGBYWGDEjJR0oOjM9PDkzODdASFxOQERXRTc4UG1RV19iZ2hnPk1xeXBkeFxlZ2P/2wBDARESEhgVGC8aGi9jQjhCY2NjY2NjY2NjY2NjY2NjY2NjY2NjY2NjY2NjY2NjY2NjY2NjY2NjY2NjY2NjY2NjY2P/wAARCABAAEADASIAAhEBAxEB/8QAHwAAAQUBAQEBAQEAAAAAAAAAAAECAwQFBgcICQoL/8QAtRAAAgEDAwIEAwUFBAQAAAF9AQIDAAQRBRIhMUEGE1FhByJxFDKBkaEII0KxwRVS0fAkM2JyggkKFhcYGRolJicoKSo0NTY3ODk6Q0RFRkdISUpTVFVWV1hZWmNkZWZnaGlqc3R1dnd4eXqDhIWGh4iJipKTlJWWl5iZmqKjpKWmp6ipqrKztLW2t7i5usLDxMXGx8jJytLT1NXW19jZ2uHi4+Tl5ufo6erx8vP09fb3+Pn6/8QAHwEAAwEBAQEBAQEBAQAAAAAAAAECAwQFBgcICQoL/8QAtREAAgECBAQDBAcFBAQAAQJ3AAECAxEEBSExBhJBUQdhcRMiMoEIFEKRobHBCSMzUvAVYnLRChYkNOEl8RcYGRomJygpKjU2Nzg5OkNERUZHSElKU1RVVldYWVpjZGVmZ2hpanN0dXZ3eHl6goOEhYaHiImKkpOUlZaXmJmaoqOkpaanqKmqsrO0tba3uLm6wsPExcbHyMnK0tPU1dbX2Nna4uPk5ebn6Onq8vP09fb3+Pn6/9oADAMBAAIRAxEAPwD0CiiigAooooAKKKKACiiigAooooAKKKKACiiigAooooAKKKKACiiigAooooAKKKKACiiigAooooAKKKKACiiigD//2Q=="

SCENARIOS = [
    ("Breaker reset", "hero_alex", 150, "Power lost on Packaging Line 2 controller. Possible tripped breaker in Panel C."),
    ("Unplugged cable", "hero_elena", 100, "Ethernet link down on Switch 4B, Port 4. ERP sync stalled."),
    ("Wet-ink signature", "hero_marcus", 75, "Invoice #9041 requires physical wet-ink signature from authorized officer."),
]
POLL_SECONDS = 1.0  # same as the app
LIMIT_SECONDS = 6.0

results: list[tuple[str, str, str]] = []


def record(status: str, name: str, detail: str = "") -> None:
    results.append((status, name, detail))
    print(f"[{status}] {name}" + (f" - {detail}" if detail else ""), flush=True)


_tokens: dict[str, str] = {}


def token_for(api: str, user_id: str) -> str:
    """Sign in with the demo login, like the app does."""
    if user_id not in _tokens:
        _tokens[user_id] = call(api, "POST", "/v1/auth/demo-login", {"user_id": user_id}, timeout=10)[1]["token"]
    return _tokens[user_id]


def call(api: str, method: str, path: str, body=None, hero=None, timeout=300):
    headers = {"Content-Type": "application/json"}
    if hero:
        headers["Authorization"] = "Bearer " + token_for(api, hero)
    data = json.dumps(body).encode() if body is not None else None
    request = urllib.request.Request(api + path, data, headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.status, json.load(response)
    except urllib.error.HTTPError as exc:
        return exc.code, json.loads(exc.read() or "null")


def wait_healthy(api: str, seconds: float = 90) -> bool:
    end = time.time() + seconds
    while time.time() < end:
        try:
            if call(api, "GET", "/v1/health", timeout=5)[0] == 200:
                return True
        except OSError:
            pass
        time.sleep(1)
    return False


def check_health(api: str) -> bool:
    try:
        status, body = call(api, "GET", "/v1/health", timeout=10)
    except OSError as exc:
        record("FAIL", "Backend reachable", str(exc))
        return False
    ok = status == 200 and body["checks"]["database"] and body["checks"]["ollama"]
    record("PASS" if ok else "FAIL", "Health: database and Ollama", json.dumps(body["checks"]))
    return ok


def check_scenarios(api: str, runs: int) -> None:
    """Routing, points and how long until a polling app sees the quest (issue 34)."""
    call(api, "POST", "/v1/demo/reset")
    seen_times: list[float] = []
    for name, hero, points, error in SCENARIOS:
        for run in range(1, runs + 1):
            label = f"{name} #{run}"
            before = {q["id"] for q in call(api, "GET", "/v1/quests", hero=hero)[1]["quests"]}
            seen_at: list[float] = []
            started = threading.Event()
            stop = threading.Event()
            t0 = [0.0]

            def poll():
                time.sleep(random.uniform(0, POLL_SECONDS))  # the app is at a random point of its cycle
                while not stop.is_set():
                    _, data = call(api, "GET", "/v1/quests", hero=hero)
                    if started.is_set() and not seen_at and any(q["id"] not in before for q in data["quests"]):
                        seen_at.append(time.time() - t0[0])
                        return
                    time.sleep(POLL_SECONDS)

            poller = threading.Thread(target=poll, daemon=True)
            poller.start()
            time.sleep(0.2)
            t0[0] = time.time()
            started.set()
            status, quest = call(api, "POST", "/v1/quests", {
                "source_system": "acceptance", "raw_error": error, "location_hint": name})
            written = time.time() - t0[0]  # the wording is finished when the request returns
            poller.join(timeout=POLL_SECONDS + 5)
            stop.set()

            routed = status == 201 and quest["assigned_hero_id"] == hero and quest["bounty_points"] == points
            record("PASS" if routed else "FAIL", f"{label}: routed to {hero}, {points} pts",
                   f"got {quest.get('assigned_hero_id')}, {quest.get('bounty_points')} pts, {quest.get('error_category')}")
            visible = seen_at[0] if seen_at else None
            if visible is not None:
                seen_times.append(visible)
            record("PASS" if visible is not None and visible <= LIMIT_SECONDS else "FAIL",
                   f"{label}: visible to a polling app within {LIMIT_SECONDS:.0f}s",
                   f"{visible:.1f}s (text complete after {written:.1f}s)" if visible is not None else "never seen")
    if seen_times:
        print(f"\nTime until visible over {len(seen_times)} runs: "
              f"best {min(seen_times):.1f}s, average {sum(seen_times) / len(seen_times):.1f}s, "
              f"worst {max(seen_times):.1f}s (limit {LIMIT_SECONDS:.0f}s)")


def check_restart_and_photo(api: str, compose: list[str], good_photo: str | None) -> None:
    call(api, "POST", "/v1/demo/reset")
    _, quest = call(api, "POST", "/v1/quests", {
        "source_system": "acceptance", "raw_error": SCENARIOS[0][3], "location_hint": "Panel C"})
    quest_id, hero = quest["quest_id"], quest["assigned_hero_id"]

    restart = subprocess.run([*compose, "restart", "backend"], capture_output=True, text=True)
    if restart.returncode != 0 or not wait_healthy(api):
        record("FAIL", "Backend restart mid-quest", (restart.stderr or "backend did not come back").strip()[-200:])
        return
    _, after = call(api, "GET", f"/v1/quests/{quest_id}")
    status, claimed = call(api, "POST", f"/v1/quests/{quest_id}/claim", hero=hero)
    ok = after["status"] == "WAITING_FOR_HERO" and status == 200 and claimed["status"] == "IN_PROGRESS"
    record("PASS" if ok else "FAIL", "Restart mid-quest, then resume with the hero's claim",
           f"after restart: {after['status']}, claim: {status} {claimed.get('status') if isinstance(claimed, dict) else ''}")

    started = time.time()
    status, blank = call(api, "POST", f"/v1/quests/{quest_id}/photo", {"image_base64": BLANK_JPEG}, hero)
    ok = status == 200 and blank["verified"] is False and blank["status"] == "NEEDS_RETRY" and bool(blank["princess_reply"])
    record("PASS" if ok else "FAIL", "Blank photo is rejected with feedback",
           f"{time.time() - started:.0f}s: {blank.get('princess_reply')}")

    if not good_photo:
        record("SKIP", "Valid photo is approved and points are awarded", "pass --good-photo with a real photo")
        return
    with open(good_photo, "rb") as handle:
        image = base64.b64encode(handle.read()).decode()
    started = time.time()
    status, good = call(api, "POST", f"/v1/quests/{quest_id}/photo", {"image_base64": image}, hero)
    ok = status == 200 and good["verified"] and good["points_awarded"] == SCENARIOS[0][2]
    record("PASS" if ok else "FAIL", "Valid photo is approved and points are awarded",
           f"{time.time() - started:.0f}s: {good.get('status')}, +{good.get('points_awarded')}, {good.get('princess_reply')}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--api-url", default="http://localhost:8000")
    parser.add_argument("--compose", default="docker compose", help="command used to restart the backend")
    parser.add_argument("--runs", type=int, default=4, help="runs per scenario for the visibility time (3 scenarios)")
    parser.add_argument("--good-photo", help="a real photo that shows the breaker fix")
    args = parser.parse_args()
    api = args.api_url.rstrip("/")

    if check_health(api):
        check_scenarios(api, args.runs)
        check_restart_and_photo(api, shlex.split(args.compose), args.good_photo)

    failed = sum(1 for status, *_ in results if status == "FAIL")
    print(f"\n{len(results) - failed - sum(1 for s, *_ in results if s == 'SKIP')} passed, "
          f"{failed} failed, {sum(1 for s, *_ in results if s == 'SKIP')} skipped")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
