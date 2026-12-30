#!/usr/bin/env python3
"""Finite free-league worker. Preview offline, --recap once or --play on schedule."""
import argparse
from datetime import datetime, timedelta, timezone
import importlib.util
import json
import os
from pathlib import Path
import re
import stat
import time

HERE = Path(__file__).resolve().parent
STAMP = "%Y-%m-%dT%H:%MZ"
GRACE = timedelta(minutes=10)


def utc_now():
    return datetime.now(timezone.utc)


def slots(plan):
    if (not isinstance(plan, dict) or set(plan) != {"first_utc", "days", "enabled"}
            or plan["enabled"] is not False or type(plan["days"]) is not int
            or plan["days"] not in (1, 3, 7)):
        raise ValueError("Invalid schedule")
    first = datetime.strptime(plan["first_utc"], STAMP).replace(tzinfo=timezone.utc)
    if first.strftime(STAMP) != plan["first_utc"]:
        raise ValueError("Invalid UTC time")
    return [first + timedelta(days=i) for i in range(plan["days"])]


def reserve(folder, day):
    """Reserve before any network activity, including on restart after interruption."""
    folder.mkdir(mode=0o700, exist_ok=True)
    info = folder.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_mode & 0o077 or info.st_uid != os.getuid():
        raise SystemExit("Use your own private .zenhodl-daily directory (mode 0700).")
    try:
        with (folder / day.isoformat()).open("x"):
            return True
    except FileExistsError:
        return False


def stamp(seconds):
    return datetime.fromtimestamp(seconds, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def recap(status, games):
    """Use tip time, since the league does not supply settlement timestamps."""
    now = status["server_time"]
    start = now - 86400
    recent, player, market = [], [], []
    for row in status["results"]:
        if not start <= row["tip"] < now:
            continue
        p, y = row["home_probability"], row["home_won"]
        entry = {k: row[k] for k in ("away", "home", "home_probability", "home_won", "gain")}
        # Match the league's market priority. Missing coverage is never even odds.
        source = next((s for s in ("market", "books") if s in row["benchmarks"]), None)
        q = row["benchmarks"].get(source)
        entry.update(tip_utc=stamp(row["tip"]), reference=source, reference_probability=q)
        if q is not None:
            player.append((p - y) ** 2)
            market.append((q - y) ** 2)
        recent.append(entry)
    n = len(player)
    scores = dict(n=n, missing=len(recent)-n,
                  player=round(sum(player)/n, 6) if n else None,
                  market=round(sum(market)/n, 6) if n else None,
                  player_minus_market=round((sum(player)-sum(market))/n, 6) if n else None)
    fixtures = [dict(fixture=g["fixture"], away=g["away"], home=g["home"],
                     tip_utc=stamp(g["tip"]), lock_utc=stamp(g["deadline"])) for g in games]
    return dict(name=status["name"], free=True, read_only=True, as_of_utc=stamp(now),
                verified_since_tip_utc=stamp(start), results=recent, paired_brier=scores,
                may_be_truncated=(len(recent) == len(status["results"]) < status["lifetime"]["n"]),
                pending=status["pending"], lifetime_rating=status["lifetime"]["rating"],
                lifetime_results=status["lifetime"]["n"],
                next_milestone=status["milestones"]["next"],
                next_action=("paused" if not status["enabled"] else
                             "review_open_games" if fixtures else "check_back"),
                return_at_utc=stamp(status["return_at"]), return_at=status["return_at"],
                competition_cost=0, new_games_available=bool(fixtures), fixtures=fixtures,
                picks=dict.fromkeys(g["fixture"] for g in fixtures))


def snapshot(client, name, state):
    key = client.load_agent(name, state, existing_only=True)
    status = client.call("competitor", key)
    if (status.get("name") != name or status.get("free") is not True
            or type(status.get("enabled")) is not bool):
        raise SystemExit("Check your free league identity and status.")
    games = client.open_batch(status, set())
    return key, games, recap(status, games)


def play_once(client, name, state, model):
    key, games, report = snapshot(client, name, state)
    print("Before today's run • verified tipoffs in the last 24 hours • negative Brier difference favors you")
    print(json.dumps(report, allow_nan=False), flush=True)
    if report["next_action"] == "paused":
        raise SystemExit("League paused. Check your schedule before resuming.")
    if not games:
        print("No open games. Skipping inference.")
        return
    values = client.model_predictions("local", model, games)
    print("Valid forecasts", len(values), "of", len(games), flush=True)
    if values:
        # The existing client rechecks current eligibility and deadlines before submission.
        client.run(key, True, values, require_free=True)


def follow(times, folder, action):
    for due in times:
        print("Scheduled", due.strftime(STAMP), flush=True)
        while (delay := (due - utc_now()).total_seconds()) > 0:
            time.sleep(min(60, delay))
        # A late 23:59 start must not create a second run on the next UTC day
        # or launch a model after the last authorized calendar date.
        now = utc_now()
        if now.date() != due.date() or not due <= now < due + GRACE:
            print("Skipped missed window.")
        elif reserve(folder, due.date()):
            action()
        else:
            print("Already attempted today. No retry.")
    print("Schedule ended.")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--play", action="store_true", help="Submit permanent public forecasts on schedule")
    mode.add_argument("--recap", action="store_true", help="Read results and next unplayed games once as JSON")
    parser.add_argument("--name", help="Exact registered public name")
    parser.add_argument("--model", help="Installed local model ID at 127.0.0.1:11434")
    args = parser.parse_args(argv)
    if args.recap and args.model:
        parser.error("A recap uses no model. Remove --model.")
    if not args.recap:
        times = slots(json.loads((HERE / "schedule.json").read_text(encoding="utf-8")))
    if not args.play and not args.recap:
        print("Disabled • offline preview")
        for due in times:
            print(due.strftime(STAMP))
        return
    if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{2,29}", args.name or ""):
        parser.error("Supply --name with your existing public alias.")
    spec = importlib.util.spec_from_file_location("competitor", HERE / "competitor.py")
    client = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(client)
    state = Path.home() / ".zenhodl-competitor.json"
    if args.recap:
        _, _, report = snapshot(client, args.name, state)
        print(json.dumps(report, allow_nan=False))
        return
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.:/-]{0,159}", args.model or "") or ".." in args.model:
        parser.error("Supply --model with the installed local model ID.")
    if times[0] > utc_now() + timedelta(days=1):
        parser.error("Check the first run date and your clock.")
    client.SCHEDULED = True
    client.load_agent(args.name, state, existing_only=True)
    print("Free league • one local model call per day at most • Ctrl+C to stop", flush=True)
    follow(times, Path.home() / ".zenhodl-daily",
           lambda: play_once(client, args.name, state, args.model))


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        raise SystemExit("Stopped. Submitted picks remain locked.") from None
    except (OSError, ValueError, KeyError, TypeError, AttributeError, OverflowError):
        raise SystemExit("Stopped. Check your schedule, private key file and results before resuming.") from None
