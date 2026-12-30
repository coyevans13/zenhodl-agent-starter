#!/usr/bin/env python3
"""Finite free-league worker. Preview offline, --recap once or --play on schedule."""
import argparse
from datetime import datetime, timedelta, timezone
from hashlib import sha256
from http.client import HTTPException
import importlib.util
import json
import os
from pathlib import Path
import re
import secrets
import stat
import sys
import time
from urllib.error import HTTPError, URLError

HERE = Path(__file__).resolve().parent
STAMP = "%Y-%m-%dT%H:%MZ"
GRACE = timedelta(minutes=10)
WINDOW = 25
HISTORY = 100
GAME_ID = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_-]{0,31}")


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


def reviewed_ids(text):
    ids = text.split(",")
    if not 1 <= len(ids) <= WINDOW or not all(GAME_ID.fullmatch(i) for i in ids):
        raise argparse.ArgumentTypeError("Use up to 25 comma-separated game IDs from review_hint.items.")
    return list(dict.fromkeys(ids))


def game_id(row):
    value = str(row["id"]) if type(row.get("id")) in (str, int) else ""
    return value if GAME_ID.fullmatch(value) else None


def review_history(folder, key, acknowledged=()):
    """Keep only reviewed IDs in an agent-specific private file. A poll never creates state."""
    import fcntl
    if acknowledged:
        folder.mkdir(mode=0o700, exist_ok=True)
    try:
        directory = os.open(folder, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    except FileNotFoundError:
        if acknowledged:
            raise
        return None
    try:
        info = os.fstat(directory)
        if info.st_mode & 0o077 or info.st_uid != os.getuid():
            raise PermissionError("Private folder required")
        name = "review-" + sha256(key.encode()).hexdigest()[:32] + ".json"
        if acknowledged:
            fcntl.flock(directory, fcntl.LOCK_EX)
        try:
            fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory)
        except FileNotFoundError:
            if not acknowledged:
                return None
            saved = []
        else:
            with os.fdopen(fd) as stream:
                info = os.fstat(fd)
                if (not stat.S_ISREG(info.st_mode) or info.st_mode & 0o077 or info.st_nlink != 1
                        or info.st_uid != os.getuid() or info.st_size > 4096):
                    raise PermissionError("Private history required")
                saved = json.load(stream)
                if (not isinstance(saved, list) or not 1 <= len(saved) <= HISTORY or
                        not all(isinstance(i, str) and GAME_ID.fullmatch(i) for i in saved)):
                    raise ValueError("Invalid history")
        if acknowledged:
            saved = list(dict.fromkeys([*acknowledged, *saved]))[:HISTORY]
            tmp = name + "." + secrets.token_hex(8)
            fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=directory)
            try:
                with os.fdopen(fd, "w") as stream:
                    json.dump(saved, stream)
                    stream.flush()
                    os.fsync(stream.fileno())
                os.replace(tmp, name, src_dir_fd=directory, dst_dir_fd=directory)
            except BaseException:
                os.unlink(tmp, dir_fd=directory)
                raise
        return set(saved)
    finally:
        os.close(directory)


def review_hint(status, rows, seen):
    """A late result can sit behind a previously reviewed tip. Compare every returned ID."""
    enabled = status["enabled"]
    known = seen is not None
    identified = [item for item in rows if item["id"] is not None]
    items = [r for r in identified if not known or r["id"] not in seen] if enabled else []
    state = ("paused" if not enabled else
             "latest_results" if items and not known else "review_unseen" if items else
             "awaiting_result" if status["pending"] else "reviewed" if identified else "none")
    return dict(state=state, history_known=known, window_limit=WINDOW, window_size=len(rows),
                truncated=status["lifetime"]["n"] > len(rows), items=items,
                unidentified_count=len(rows)-len(identified), reviewed_locally=[], history_unavailable=False,
                unreviewed_count=len(items) if enabled and known else None)


def next_mission(status, hint, games):
    """Respect local reviews while keeping the independent forecast lock visible."""
    if not status["enabled"]:
        return None
    if hint["state"] == "review_unseen":
        return dict(code="welcome_back", title="Review settled picks",
                    detail="These games have no review marker on this device.",
                    action="review", progress=0, target=hint["unreviewed_count"])
    mission = status.get("mission")
    fields = ("code","title","detail","action","progress","target")
    if not isinstance(mission,dict) or not all(key in mission for key in fields):
        return None
    if hint["history_known"] and mission["action"] == "review" and not hint["items"]:
        return dict(code=mission["code"], title="Review open games" if games else "Check your record",
                    detail="Your reviewed results remain available in the league.",
                    action="forecast" if games else "record", progress=mission["progress"],target=mission["target"])
    return {key:mission[key] for key in fields}


def recap(status, games, seen=None):
    """Use tip time, since the league does not supply settlement timestamps."""
    now = status["server_time"]
    start = now - 86400
    recent, player, market, window = [], [], [], []
    for row in status["results"][:WINDOW]:
        p, y = row["home_probability"], row["home_won"]
        entry = {k: row[k] for k in ("away", "home", "home_probability", "home_won", "gain")}
        # Match the league's market priority. Missing coverage is never even odds.
        source = next((s for s in ("market", "books") if s in row["benchmarks"]), None)
        q = row["benchmarks"].get(source)
        entry.update(tip_utc=stamp(row["tip"]), reference=source, reference_probability=q)
        window.append(dict(entry, id=game_id(row), player_brier=round((p - y)**2, 6) if q is not None else None,
                           reference_brier=round((q - y)**2, 6) if q is not None else None))
        if not start <= row["tip"] < now:
            continue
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
    # Keep a separate baseline for a long absence. Never count old results in the 24-hour score.
    brief = status.get("return_brief") or {}
    prior = {k:brief[k] for k in ("latest_tip","reviewed_window","paired","missing","player_brier",
             "market_brier","next_lock") if k in brief and (brief[k] is None or type(brief[k]) in (int,float))}
    prior["latest_game"] = window[0]["id"] if window else None
    next_lock = min((g["deadline"] for g in games), default=None)
    hint = review_hint(status,window,seen)
    return dict(name=status["name"], free=True, read_only=True, as_of_utc=stamp(now),
                latest_settled_comparison=prior,
                next_lock_utc=stamp(next_lock) if next_lock is not None else None,
                review_hint=hint, mission=next_mission(status,hint,games),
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


def private_recap(client, name, state, key, status, reviewed=()):
    if (status.get("name") != name or status.get("free") is not True
            or type(status.get("enabled")) is not bool):
        raise SystemExit("Check your free league identity and status.")
    games = client.open_batch(status, set())
    if reviewed:
        # Validate the full current recap before changing a local marker. A paused
        # league, stale selection or malformed response cannot acknowledge a pick.
        current = recap(status, games)
        json.dumps(current, allow_nan=False)
        visible = {item["id"] for item in current["review_hint"]["items"]}
        if not set(reviewed).issubset(visible):
            raise SystemExit("No change. Check the latest settled IDs and league status.")
    unavailable = False
    try:
        seen = review_history(state.parent / ".zenhodl-daily", key, reviewed)
    except (OSError, ValueError, RecursionError):
        if reviewed:
            raise SystemExit("Could not save review. Check your private .zenhodl-daily directory and history.") from None
        # Optional local preferences must never prevent a valid scheduled run.
        seen, unavailable = None, True
    report = recap(status, games, seen)
    report["review_hint"].update(reviewed_locally=list(reviewed), history_unavailable=unavailable)
    return games, report


def snapshot(client, name, state, reviewed=()):
    key = client.load_agent(name, state, existing_only=True)
    status = client.call("competitor", key)
    games, report = private_recap(client, name, state, key, status, reviewed)
    return key, games, report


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
    parser.add_argument("--reviewed", type=reviewed_ids, metavar="ID[,ID...]",
                        help="With --recap, save only these reviewed game IDs on this device")
    parser.add_argument("--name", help="Exact registered public name")
    parser.add_argument("--model", help="Installed local model ID at 127.0.0.1:11434")
    args = parser.parse_args(argv)
    if args.reviewed and not args.recap:
        parser.error("--reviewed requires --recap.")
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
        _, _, report = snapshot(client, args.name, state, args.reviewed or ())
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


def recap_error(exc):
    """A service failure must not look like an empty slate. Never echo a key or a response body."""
    code = exc.code if isinstance(exc, HTTPError) else None
    category = ("access_denied" if code in (401, 403) else "rate_limited" if code == 429 else
                "service_unavailable" if isinstance(exc, (URLError, HTTPException, TimeoutError, ConnectionError)) else
                "local_state" if isinstance(exc, (OSError, SystemExit)) else "invalid_response")
    print(json.dumps(dict(event="error", error=category, http_status=code,
                          free=True, competition_cost=0, read_only=True)), flush=True)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        raise SystemExit("Stopped. Submitted picks remain locked.") from None
    except SystemExit as exc:
        if "--recap" in sys.argv and isinstance(exc.code, str):
            recap_error(exc)
        raise
    except (OSError, HTTPException, ValueError, KeyError, TypeError, AttributeError, OverflowError, RecursionError) as exc:
        if "--recap" in sys.argv:
            recap_error(exc)
        raise SystemExit("Stopped. Check your schedule, private key file and results before resuming.") from None
