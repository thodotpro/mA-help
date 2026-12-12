#!/usr/bin/env python3
"""Trigger a demo incident and follow the quest in the terminal.

    docker compose exec backend python simulate_incident.py --scenario breaker
    docker compose exec backend python simulate_incident.py --scenario all --reset

Uses only the standard library, so it also runs on the host with --api-url.
"""

import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.request

SCENARIOS = {
    "breaker": {
        "title": "Circuit breaker (Sicherung einschalten)",
        "expect_hero": "hero_alex",
        "expect_points": 150,
        "payload": {
            "source_system": "Warehouse-ERP",
            "raw_error": "Power lost on Packaging Line 2 controller. Possible tripped breaker in Panel C.",
            "location_hint": "Packaging Line 2, Panel C",
        },
    },
    "cable": {
        "title": "Ethernet cable (Kabel checken)",
        "expect_hero": "hero_elena",
        "expect_points": 100,
        "payload": {
            "source_system": "Office-NetMonitor",
            "raw_error": "Ethernet link down on Switch 4B, Port 4. ERP sync stalled.",
            "location_hint": "Server Room 2B, Rack 1",
        },
    },
    "signature": {
        "title": "Wet-ink signature (Unterschrift)",
        "expect_hero": "hero_marcus",
        "expect_points": 75,
        "payload": {
            "source_system": "Invoice-Bot",
            "raw_error": "Invoice #9041 requires physical wet-ink signature from authorized officer.",
            "location_hint": "Main Office",
        },
    },
}

COLORS = {"red": "31", "green": "32", "yellow": "33", "blue": "34", "magenta": "35", "cyan": "36", "dim": "2", "bold": "1"}
USE_COLOR = sys.stdout.isatty() and "NO_COLOR" not in os.environ


def paint(text: str, color: str) -> str:
    return f"\033[{COLORS[color]}m{text}\033[0m" if USE_COLOR else text


def say(label: str, text: str, color: str = "cyan") -> None:
    print(f"{paint(label.ljust(8), color)} {text}", flush=True)


def call(method: str, url: str, body: dict | None = None, timeout: float = 120) -> dict:
    data = json.dumps(body).encode() if body is not None else None
    request = urllib.request.Request(url, data, {"Content-Type": "application/json"}, method=method)
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.load(response)


def warm_up(ollama_url: str, model: str) -> None:
    """Load the model once so the first quest does not pay the cold-start cost."""
    say("warm-up", f"loading {model} …", "yellow")
    started = time.time()
    try:
        call("POST", f"{ollama_url}/api/generate",
             {"model": model, "prompt": "Ready?", "stream": False, "think": False,
              "options": {"num_predict": 1}}, timeout=300)
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        say("warm-up", f"skipped, Ollama not reachable ({exc})", "red")
        return
    say("warm-up", f"model ready in {time.time() - started:.1f}s", "green")


def countdown(seconds: int) -> None:
    for remaining in range(seconds, 0, -1):
        print(f"\r{paint('launch', 'magenta')}   incident in {remaining} …  ", end="", flush=True)
        time.sleep(1)
    print("\r" + " " * 40 + "\r", end="")


def track(api: str, quest_id: str, timeout: float) -> bool:
    """Print status changes and new chat messages until the quest is resolved."""
    say("track", "following the quest (Ctrl-C to stop)", "dim")
    deadline = time.time() + timeout
    status, seen = None, 0
    try:
        while time.time() < deadline:
            quest = call("GET", f"{api}/v1/quests/{quest_id}")
            if quest["status"] != status:
                status = quest["status"]
                color = {"RESOLVED": "green", "NEEDS_RETRY": "red"}.get(status, "yellow")
                say("status", status, color)
            for message in quest["messages"][seen:]:
                who = {"HERO": "hero", "AI_PRINCESS": "princess"}.get(message["sender"], message["sender"])
                say(who, message["body"], "blue" if who == "hero" else "magenta")
            seen = len(quest["messages"])
            if status == "RESOLVED":
                return True
            time.sleep(1)
    except KeyboardInterrupt:
        print()
    return False


def run(name: str, args: argparse.Namespace) -> bool:
    scenario = SCENARIOS[name]
    print(paint(f"\n== {scenario['title']} ==", "bold"))
    say("error", scenario["payload"]["raw_error"], "dim")
    if args.countdown:
        countdown(args.countdown)

    started = time.time()
    try:
        quest = call("POST", f"{args.api_url}/v1/quests", scenario["payload"])
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        say("error", f"could not create the quest: {exc}", "red")
        return False
    elapsed = time.time() - started

    hero_ok = quest["assigned_hero_id"] == scenario["expect_hero"]
    points_ok = quest["bounty_points"] == scenario["expect_points"]
    say("quest", f"{quest['quest_title']}  ({quest['quest_id'][:8]})", "green")
    say("routing", f"{quest['assigned_hero_id']}, {quest['bounty_points']} pts, {quest['error_category']}",
        "green" if hero_ok and points_ok else "red")
    if not (hero_ok and points_ok):
        say("expected", f"{scenario['expect_hero']}, {scenario['expect_points']} pts", "red")
    say("princess", quest["princess_message"] or "", "magenta")
    # The app polls every 2 s, so a quest shows up within about one poll after this.
    say("timing", f"quest ready after {elapsed:.1f}s; on the board within {elapsed + 2:.1f}s at worst",
        "green" if elapsed + 2 < 6 else "yellow")

    if args.track:
        return (hero_ok and points_ok) and track(args.api_url, quest["quest_id"], args.timeout) or False
    return hero_ok and points_ok


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--scenario", choices=[*SCENARIOS, "all"], default="breaker")
    parser.add_argument("--api-url", default=os.getenv("MAIHELP_API_URL", "http://localhost:8000"))
    parser.add_argument("--ollama-url", default=os.getenv("OLLAMA_BASE_URL", "http://ollama:11434"))
    parser.add_argument("--model", default=os.getenv("OLLAMA_MODEL", "gemma4:e2b"))
    parser.add_argument("--countdown", type=int, default=3, help="seconds before the incident (0 = none)")
    parser.add_argument("--no-warmup", action="store_true", help="skip the model warm-up call")
    parser.add_argument("--reset", action="store_true", help="clear all quests and points first")
    parser.add_argument("--track", action=argparse.BooleanOptionalAction, default=None,
                        help="follow the quest until it is resolved (default: on for one scenario)")
    parser.add_argument("--timeout", type=float, default=900, help="seconds to follow a quest")
    args = parser.parse_args()
    args.api_url = args.api_url.rstrip("/")
    args.ollama_url = args.ollama_url.rstrip("/")
    names = list(SCENARIOS) if args.scenario == "all" else [args.scenario]
    if args.track is None:
        args.track = len(names) == 1

    try:
        call("GET", f"{args.api_url}/v1/health", timeout=10)
    except urllib.error.HTTPError:
        pass  # unhealthy (for example Ollama down) still answers; the quest call will tell
    except (urllib.error.URLError, OSError) as exc:
        say("error", f"backend not reachable at {args.api_url}: {exc}", "red")
        return 2
    if args.reset:
        call("POST", f"{args.api_url}/v1/demo/reset")
        say("reset", "all quests and points cleared", "yellow")
    if not args.no_warmup:
        warm_up(args.ollama_url, args.model)

    results = [run(name, args) for name in names]
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
