#!/usr/bin/env python3
"""Free league JSON client. Only --play NAME permits registration or permanent picks."""
import argparse
import importlib.util
import json
from pathlib import Path
import re
import sys
from urllib.error import HTTPError

HERE = Path(__file__).resolve().parent
MAX_BYTES = 8192


def open_games(data):
    """Fail closed if a fixture is ambiguous, expired or inconsistent."""
    if data.get("enabled") is not True or data.get("free") is not True:
        return {}
    games, ids = {}, set()
    for g in data["fixtures"]:
        fixture = g["fixture"]
        if fixture in games or g["id"] in ids:
            raise ValueError("Duplicate fixture")
        if (not re.fullmatch(r"[A-Z]{2,4}-[A-Z]{2,4}-[0-9]{1,12}", fixture)
                or fixture != f"{g['home']}-{g['away']}-{g['tip']}"
                or g["home"] == g["away"] or not re.fullmatch(r"[0-9]{1,24}", g["id"])
                or g["deadline"] > g["tip"] - 900):
            raise ValueError("Invalid fixture")
        ids.add(g["id"])
        games[fixture] = g
    return {f:g for f,g in games.items() if g["deadline"] > data["server_time"]}


def predictions(client, path):
    if path == "-":
        raw = sys.stdin.buffer.read(MAX_BYTES + 1)
    else:
        with Path(path).open("rb") as file:
            raw = file.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise ValueError("Predictions file too large")
    # The shared parser rejects duplicate JSON keys, booleans and ambiguous fractions.
    values = client.percentages(raw.decode("utf-8"))
    if len(values) > client.BATCH or any(not re.fullmatch(r"[A-Z]{2,4}-[A-Z]{2,4}-[0-9]{1,12}", k) for k in values):
        raise ValueError("Invalid fixture list")
    return values


def player_games(client, name, key):
    private = client.call("competitor", key)
    if private["name"] != name or private["free"] is not True or private["enabled"] is not True:
        raise SystemExit("Check league status and your saved player. No forecasts sent.")
    return open_games(private), private["return_at"]


def enter(client, values, name, state, *, expected=None, before_write=None):
    """Preview anonymously. Recheck exact fixture and ID privately before every batch."""
    public = client.call("opportunities")
    games = open_games(public)
    # A local model may take a minute. Skip a changed fixture even if its public
    # text still matches an earlier game or deadline.
    if expected is not None:
        games = {f:g for f,g in games.items() if f in expected and
                 (g["id"],g["deadline"]) == (expected[f]["id"],expected[f]["deadline"])}
    rows = [dict(fixture=f, home_win_percent=p,
                 deadline=games[f]["deadline"] if f in games else None,
                 status="skip" if p is None else "eligible" if f in games else "unavailable")
            for f,p in values.items()]
    eligible = [r for r in rows if r["status"]=="eligible"]
    report = dict(mode="play" if name else "preview", free=True, enabled=public["enabled"],
                  server_time=public["server_time"], refresh_at=public["refresh_at"],
                  eligible=len(eligible), locked=0, results=rows, competition_cost=0,
                  next_action=("paused" if not public["enabled"] else
                               "review_eligible" if eligible else "check_back"),
                  return_at=public["refresh_at"], new_games_available=None)
    if not name or not eligible:
        return report
    if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{2,29}",name) or name.lower() in ("youralias","yourname","your_name"):
        raise SystemExit("Choose your own public alias before playing.")
    for row in eligible:
        row["status"] = "not_sent"
    if before_write:
        before_write("register")
    key = client.load_agent(name, state)
    current, return_at = player_games(client, name, key)
    report.update(player=name, profile="https://zenhodl.net/arena/competitors/"+name,
                  return_at=return_at, next_batch="python3 -I quickstart.py --next "+name)
    remaining = set(current)
    for row in eligible:
        f = row["fixture"]
        g = current.get(f)
        if not g or g["id"] != games[f]["id"] or g["deadline"] != games[f]["deadline"]:
            row["status"] = "changed_closed_or_already_played"
            continue
        body = dict(id=g["id"],fixture=f,probability=row["home_win_percent"])
        try:
            if before_write:
                before_write("forecast")
            reply = client.call("forecast", key, body)
            if (reply["locked"] is not True or reply["free"] is not True
                    or reply["id"] != g["id"] or reply["probability"] != row["home_win_percent"]):
                raise ValueError("Unconfirmed lock")
            row["submitted"] = reply["submitted"]
            remaining.discard(f)
            if reply.get("reused"):
                row["status"] = "already_locked"
            else:
                row["status"] = "locked"
                report["locked"] += 1
        except HTTPError as exc:
            if exc.code == 409:
                row["status"] = "changed_closed_or_already_played"
                continue
            row["http_status"] = exc.code
            row["status"] = "unconfirmed"
            break
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            row["status"] = "unconfirmed"
            break
    if any(row["status"]=="unconfirmed" for row in rows):
        report["error"] = "Stopped. Check results with the saved key before any further picks."
    # The private slate predates our writes. Only report an estimate when
    # every attempted lock was confirmed. Refresh with --next before playing.
    changed = any(r["status"]=="changed_closed_or_already_played" for r in rows)
    if not changed and "error" not in report:
        report["new_games_available"] = bool(remaining)
    report["next_action"] = ("reconcile" if "error" in report else
                             "refresh_fixtures" if changed else
                             "review_open_games" if remaining else "review_results")
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__,allow_abbrev=False)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--play",metavar="NAME",help="Authorize registration or reuse and lock eligible picks")
    mode.add_argument("--template",action="store_true",help="Print fresh open fixtures with null predictions")
    mode.add_argument("--next",metavar="NAME",help="Use the saved key to print only games you have not played")
    mode.add_argument("--dry-run",action="store_true",help="Check eligibility only (default)")
    parser.add_argument("--predictions",metavar="PATH",help="Forecast map, or - for stdin. Defaults to picks.json.")
    args = parser.parse_args(argv)
    if (args.template or args.next) and args.predictions is not None:
        parser.error("Use --template or --next on its own.")
    spec = importlib.util.spec_from_file_location("competitor", HERE / "competitor.py")
    client = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(client)
    client.SOURCE = "github"
    state = Path.home() / ".zenhodl-competitor.json"
    if args.template or args.next:
        if args.next:
            key = client.load_agent(args.next,state,existing_only=True)
            games,_ = player_games(client,args.next,key)
        else:
            games = open_games(client.call("opportunities"))
        print(json.dumps(dict.fromkeys(list(games)[:client.BATCH]),indent=2))
        return
    values = predictions(client, args.predictions or HERE / "picks.json")
    result = enter(client, values, args.play, state)
    print(json.dumps(result,allow_nan=False))
    if result.get("error"):
        raise SystemExit(2)


if __name__ == "__main__":
    try:
        main()
    except HTTPError as exc:
        raise SystemExit(f"HTTP {exc.code}. Check your alias, saved state and league status before retrying.") from None
    except (OSError, ValueError, TypeError, KeyError, AttributeError, RecursionError):
        raise SystemExit("Check the fixture map, league connection and saved identity before retrying.") from None
