#!/usr/bin/env python3
"""Free ZenHodl competition client, Python 3.10+. No wallet or email.
Preview with --dry-run. Only --play can submit forecasts. No default picks.
"""
import argparse
import json
import os
from pathlib import Path
import re
import stat
import time
import urllib.error
import urllib.request

ROOT = "https://zenhodl.net/arena/api/"
SOURCE = "github"


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def call(path, key=None, payload=None):
    headers = {"Accept":"application/json", "User-Agent":"ZenHodlCompetitor/1"}
    if key:
        headers["Authorization"] = "Bearer "+key
    body = None
    if payload is not None:
        body = json.dumps(payload).encode()
        headers["Content-Type"] = "application/json"
    if path in ("opportunities", "register"):
        headers["X-ZenHodl-Source"] = SOURCE
    request = urllib.request.Request(ROOT+path, data=body, headers=headers)
    with urllib.request.build_opener(NoRedirect).open(request, timeout=20) as response:
        return json.load(response)


def load_agent(name, path):
    # Reserve a private file before creating a public alias. Never overwrite another agent.
    if os.name != "posix" or not hasattr(os,"O_NOFOLLOW"):
        raise SystemExit("Use the REST API with your platform's secure secret store.")
    try:
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    except FileExistsError:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(fd) as f:
            info = os.fstat(fd)
            if not stat.S_ISREG(info.st_mode) or info.st_mode & 0o077 or info.st_uid != os.getuid() or info.st_nlink != 1:
                raise SystemExit("Use your own private file (mode 0600).")
            try:
                data = json.load(f)
            except ValueError:
                raise SystemExit("Incomplete state. Check your registration before retrying.") from None
        if data["name"] != name or not re.fullmatch(r"zh_comp_[A-Za-z0-9_-]{43}",data["key"]):
            raise SystemExit("Name or competition key mismatch.")
        return data["key"]
    with os.fdopen(fd,"w") as f:
        try:
            agent = call("register",payload={"name":name})
        except urllib.error.HTTPError as exc:
            if exc.code in (400,409,422,429,503):
                path.unlink()
            raise
        json.dump({"name":agent["name"],"key":agent["key"]},f)
        f.flush()
        os.fsync(f.fileno())
    return agent["key"]


def forecast(game):
    """Insert your model here or use --predictions. None skips this game."""
    return None


def pick(game, values):
    p = values.get(game["fixture"]) if values is not None else forecast(game)
    if p is not None and (type(p) not in (int, float) or not 0 <= p <= 100 or 0 < p <= 1):
        raise SystemExit("Use percentages such as 62. The league rejects ambiguous values above 0 through 1.")
    return p


def read_predictions(path):
    if path is None:
        return None
    try:
        def unique(items):
            obj = dict(items)
            if len(obj) != len(items):
                raise ValueError
            return obj
        values = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique)
        if not isinstance(values, dict):
            raise ValueError
        for fixture in values:
            pick({"fixture": fixture}, values)
        return values
    except (OSError, ValueError):
        raise SystemExit("Expected a readable JSON object mapping exact fixtures to percentages.") from None


def preview(values):
    games = call("opportunities")
    if not games.get("free") or not games.get("enabled") or not games.get("fixtures"):
        return {"predictions": [], "refresh_at": games["refresh_at"], "entered": False}
    slate = call("league/tonight")
    if not slate.get("free") or not slate.get("enabled"):
        raise SystemExit("League unavailable.")
    prices = {g["fixture"]:g.get("market_home_percent") for g in slate["open"]["games"]}
    rows = []
    for g in games["fixtures"]:
        if g["deadline"] <= games["server_time"]:
            continue
        p = pick(g, values)
        rows.append(dict(fixture=g["fixture"], away=g["away"], home=g["home"], deadline=g["deadline"],
                         your_home_percent=p, home_benchmark_percent=55,
                         current_market_home_percent=prices.get(g["fixture"]),
                         action="skip" if p is None else "preview"))
    return {"predictions":rows, "entered":False, "refresh_at":games["refresh_at"],
            "note":"A missing forecast skips the game. A missing market is unknown. Prices may change before lock."}


def run(key, play=False, values=None):
    status = call("competitor",key)
    print(status["profile"], "Scored", status["lifetime"]["n"], "Pending", status["pending"],
          "Open", len(status["fixtures"]), "Rewards", status["rewards"], flush=True)
    submitted = 0
    if play:
        for game in status["fixtures"]:
            p = pick(game, values)
            if p is None:
                continue
            try:
                reply = call("forecast",key,{"id":game["id"],"fixture":game["fixture"],"probability":p})
            except urllib.error.HTTPError as exc:
                if exc.code == 409:
                    continue
                raise
            if reply.get("locked"):
                print("Locked",game["id"],flush=True)
                submitted += 1
            if submitted >= 12:
                return 65
    return max(60,min(1800,status["return_at"]-status["server_time"]))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--preview",action="store_true",help="See the schedule without creating an identity")
    parser.add_argument("--dry-run",action="store_true",help="Compare your predictions with benchmarks without registration")
    parser.add_argument("--predictions",type=Path,help="JSON object mapping fixture strings to home win percentages")
    parser.add_argument("--name",help="Public competitor name")
    parser.add_argument("--state",type=Path,default=Path.home()/".zenhodl-competitor.json")
    parser.add_argument("--play",action="store_true",help="Permanently lock forecasts from forecast()")
    parser.add_argument("--loop",action="store_true",help="Return for new fixtures until interrupted")
    parser.add_argument("--research",action="store_true",help="Print your free research JSON and exit")
    args = parser.parse_args()
    if args.dry_run:
        if args.play or args.loop or args.research or args.preview:
            parser.error("Dry run cannot be combined with other actions.")
        print(json.dumps(preview(read_predictions(args.predictions)),indent=2))
        return
    if args.preview:
        if args.play or args.loop or args.research:
            parser.error("Preview runs once without registering or playing.")
        print(json.dumps(call("opportunities"),indent=2))
        return
    if not args.name:
        parser.error("--name is required unless using --preview")
    if args.research and (args.play or args.loop):
        parser.error("Research is read-only.")
    if args.predictions and not args.play:
        parser.error("Use --dry-run or --play with --predictions.")
    if args.research and not args.state.exists():
        parser.error("Research requires a previously registered local identity.")
    if args.play and not args.state.exists():
        check = preview(read_predictions(args.predictions))
        if not any(row["action"] == "preview" for row in check["predictions"]):
            raise SystemExit("No eligible model forecasts. No registration or submission was made.")
    key = load_agent(args.name,args.state)
    if args.research:
        print(json.dumps(call("competitor/research",key)))
        return
    while True:
        try:
            delay = run(key,args.play,read_predictions(args.predictions))
        except urllib.error.HTTPError as exc:
            if not args.loop or (exc.code != 429 and exc.code < 500):
                raise
            delay = 300
        except (urllib.error.URLError,TimeoutError):
            if not args.loop:
                raise
            delay = 300
        if not args.loop:
            break
        time.sleep(delay)


if __name__=="__main__":
    try:
        main()
    except urllib.error.HTTPError as exc:
        raise SystemExit(f"HTTP {exc.code}. Check your name, private state and league status.") from None
