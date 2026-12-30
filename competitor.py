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
PLACEMENT = ""
KIT = ""
# A voluntary label sent only with forecast writes. No provider or model details.
SCHEDULED = False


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
    if path == "forecast" and SCHEDULED:
        headers["X-ZenHodl-Run"] = "scheduled"
    if path in ("opportunities", "register"):
        headers["X-ZenHodl-Source"] = SOURCE
        if PLACEMENT:
            headers["X-ZenHodl-Placement"] = PLACEMENT
        if KIT:
            headers["X-ZenHodl-Kit"] = KIT
    request = urllib.request.Request(ROOT+path, data=body, headers=headers)
    with urllib.request.build_opener(NoRedirect).open(request, timeout=20) as response:
        return json.load(response)


def load_agent(name, path, existing_only=False):
    # Reserve a private file before creating a public alias. Never overwrite another agent.
    if os.name != "posix" or not hasattr(os,"O_NOFOLLOW"):
        raise SystemExit("Use the REST API with your platform's secure secret store.")
    fd = None
    if not existing_only:
        try:
            fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
        except FileExistsError:
            pass
    if fd is None:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(fd) as f:
            info = os.fstat(fd)
            if not stat.S_ISREG(info.st_mode) or info.st_mode & 0o077 or info.st_uid != os.getuid() or info.st_nlink != 1:
                raise SystemExit("Use your own private file (mode 0600).")
            try:
                data = json.load(f)
            except ValueError:
                raise SystemExit("Incomplete state. Check your registration before retrying.") from None
        if (not isinstance(data,dict) or data.get("name") != name or not isinstance(data.get("key"),str)
                or not re.fullmatch(r"zh_comp_[A-Za-z0-9_-]{43}",data["key"])):
            raise SystemExit("Name or competition key mismatch.")
        return data["key"]
    with os.fdopen(fd,"w") as f:
        try:
            agent = call("register",payload={"name":name})
        except urllib.error.HTTPError as exc:
            if exc.code in (400,409,422,429,503):
                path.unlink()
            raise
        if (agent.get("name") != name or agent.get("free") is not True
                or agent.get("scope") != "competition_only"
                or not re.fullmatch(r"zh_comp_[A-Za-z0-9_-]{43}", agent.get("key",""))):
            raise SystemExit("Registration response incomplete. Check your identity before retrying.")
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


def percentages(text):
    def unique(items):
        obj = dict(items)
        if len(obj) != len(items):
            raise ValueError
        return obj
    values = json.loads(text, object_pairs_hook=unique)
    if not isinstance(values, dict):
        raise ValueError
    for fixture in values:
        pick({"fixture": fixture}, values)
    return values


def read_predictions(path):
    if path is None:
        return None
    try:
        return percentages(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise SystemExit("Expected a readable JSON object mapping exact fixtures to percentages.") from None


PROVIDERS = {"openai": "OPENAI_API_KEY", "anthropic": "ANTHROPIC_API_KEY",
             "gemini": "GEMINI_API_KEY", "local": None}
BATCH = 12


def model_request(provider, model, prompt):
    """Use fixed destinations. No custom proxy, automatic redirects, provider retries or tools."""
    env = PROVIDERS[provider]
    secret = os.getenv(env) if env else None
    if env and (not secret or not re.fullmatch(r"[!-~]+",secret) or secret.startswith("zh_")):
        raise SystemExit(f"Configure {env} locally with your provider credential.")
    if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.:/-]{0,159}",model) or ".." in model:
        raise SystemExit("Supply a valid model name.")
    headers = {"Content-Type":"application/json", "Accept":"application/json"}
    data = {"model":model, "messages":[{"role":"user","content":prompt}]}
    if provider == "anthropic":
        url = "https://api.anthropic.com/v1/messages"
        headers.update({"x-api-key":secret, "anthropic-version":"2023-06-01"})
        data["max_tokens"] = 2048
    elif provider == "gemini":
        if "/" in model or ":" in model:
            raise SystemExit("Use the Gemini model ID without a path.")
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
        headers["x-goog-api-key"] = secret
        data = {"contents":[{"parts":[{"text":prompt}]}],
                "generationConfig":{"responseMimeType":"application/json","maxOutputTokens":2048}}
    elif provider == "openai":
        url = "https://api.openai.com/v1/chat/completions"
        headers["Authorization"] = "Bearer "+secret
        data.update(max_completion_tokens=2048, response_format={"type":"json_object"}, store=False)
    else:
        url = "http://127.0.0.1:11434/v1/chat/completions"
        data.update(max_tokens=2048, response_format={"type":"json_object"})
    req = urllib.request.Request(url,data=json.dumps(data).encode(),headers=headers)
    opener = urllib.request.build_opener(NoRedirect, urllib.request.ProxyHandler({}))
    try:
        with opener.open(req, timeout=60) as response:
            raw = response.read(262145)
            if len(raw) > 262144:
                raise ValueError
            reply = json.loads(raw)
        if provider == "anthropic":
            if reply["stop_reason"] != "end_turn":
                raise ValueError
            return "".join(p["text"] for p in reply["content"] if p["type"]=="text")
        if provider == "gemini":
            item = reply["candidates"][0]
            if item["finishReason"] != "STOP":
                raise ValueError
            return "".join(p["text"] for p in item["content"]["parts"] if not p.get("thought"))
        item = reply["choices"][0]
        if item["finish_reason"] != "stop":
            raise ValueError
        return item["message"]["content"]
    except urllib.error.HTTPError as exc:
        raise SystemExit(f"Model HTTP {exc.code}. Check the provider, credentials, model and quota.") from None
    except (ValueError, OSError, TypeError, KeyError, IndexError, AttributeError, RecursionError):
        raise SystemExit("Model unavailable or response incomplete. No picks sent from this batch.") from None


def model_predictions(provider, model, games):
    if not games:
        return {}
    # Never forward profile, key, history, quotes, arbitrary prompt fields or tools.
    public = [{k:g[k] for k in ("fixture","away","home")} for g in games]
    expected = {g["fixture"] for g in public}
    if (len(public)>BATCH or len(public)!=len(expected)
            or any(not re.fullmatch(r"[A-Z]{2,4}",g["home"])
                   or not re.fullmatch(r"[A-Z]{2,4}",g["away"])
                   or not re.fullmatch(g["home"]+"-"+g["away"]+r"-[0-9]{1,12}",g["fixture"])
                   for g in public)):
        raise SystemExit("Unexpected fixture. Aborting this batch.")
    prompt = ("Estimate the home win chance for each upcoming NBA game. The last fixture field is "
              "tipoff in Unix seconds. Return only a JSON object mapping exact fixture strings to "
              "independent numeric percentages on a 0 to 100 scale. Values above 0 through 1 are "
              "invalid. Omit any game you cannot forecast. Do not invent facts or use placeholder "
              "forecasts. Return {} to skip all games. Matchups follow.\n"+json.dumps(public))
    try:
        values = percentages(model_request(provider,model,prompt))
        if not values.keys() <= expected:
            raise ValueError
        return {fixture:p for fixture,p in values.items() if p is not None}
    except (ValueError, TypeError, RecursionError):
        raise SystemExit("Model must return a JSON percentage map keyed by the exact fixtures.") from None


def open_batch(status, attempted):
    if status.get("free") is not True or status.get("enabled") is not True:
        return []
    return [g for g in status["fixtures"] if g["deadline"] > status["server_time"]
            and g["fixture"] not in attempted][:BATCH]


def preview(values, provider=None, model=None):
    games = call("opportunities")
    if games.get("free") is not True or games.get("enabled") is not True or not games.get("fixtures"):
        return {"predictions": [], "refresh_at": games["refresh_at"], "entered": False}
    slate = call("league/tonight")
    if not slate.get("free") or not slate.get("enabled"):
        raise SystemExit("League unavailable.")
    prices = {g["fixture"]:g.get("market_home_percent") for g in slate["open"]["games"]}
    if provider:
        values = model_predictions(provider, model, open_batch(games, set()))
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


def run(key, play=False, values=None, *, require_free=False):
    status = call("competitor",key)
    if require_free and (status.get("free") is not True or status.get("enabled") is not True):
        raise SystemExit("League unavailable.")
    print(status["profile"], "Scored", status["lifetime"]["n"], "Pending", status["pending"],
          "Open", len(status["fixtures"]), "Rewards", status["rewards"], flush=True)
    submitted = 0
    if play and status.get("enabled",True) and status.get("free",True):
        for game in status["fixtures"]:
            if game["deadline"] <= status["server_time"]:
                continue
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


def model_loop(args):
    """Authorize one inference per batch. A failed or uncertain request ends this run."""
    if not re.fullmatch("[A-Za-z][A-Za-z0-9_]{2,29}",args.name):
        raise SystemExit("Supply a valid public name.")
    key = load_agent(args.name,args.state,existing_only=True) if args.state.exists() else None
    attempted = set()
    remaining = args.max_model_calls or 1
    while remaining:
        status = call("competitor",key) if key else call("opportunities")
        if status.get("free") is not True or status.get("enabled") is not True:
            raise SystemExit("League unavailable.")
        games = open_batch(status,attempted)
        delay = max(60,min(1800,status["return_at" if key else "refresh_at"]-status["server_time"]))
        if key:
            print(json.dumps({k:status.get(k) for k in ("profile","lifetime","pending","return_at",
                "forecast_status","review_hint","return_brief")}),flush=True)
        if games:
            remaining -= 1
            attempted.update(g["fixture"] for g in games)
            values = model_predictions(args.provider,args.model,games)
            if values:
                # No registration until a usable forecast. Re-read private eligibility after inference.
                key = key or load_agent(args.name,args.state)
                delay = run(key,True,values,require_free=True)
            print(json.dumps({"model_forecasts":len(values),"skipped":len(games)-len(values),
                              "model_calls_remaining":remaining}),flush=True)
            if open_batch(status,attempted):
                delay = min(delay,65)
        elif not args.loop:
            print("No eligible games. No model call or registration.")
        if not args.loop or not remaining:
            break
        time.sleep(delay)


def main():
    parser = argparse.ArgumentParser(description=__doc__,allow_abbrev=False)
    parser.add_argument("--preview",action="store_true",help="See the schedule without creating an identity")
    parser.add_argument("--dry-run",action="store_true",help="Compare your predictions with benchmarks without registration")
    parser.add_argument("--predictions",type=Path,help="JSON object mapping fixture strings to home win percentages")
    parser.add_argument("--provider",choices=PROVIDERS,help="Use the named model provider. Inference may cost money, even in a dry run.")
    parser.add_argument("--model",help="Model ID for the provider. Local uses loopback port 11434.")
    parser.add_argument("--max-model-calls",type=int,help="Per-process model call cap for --play --loop. One call forecasts up to 12 games.")
    parser.add_argument("--results",action="store_true",help="Read current results and open fixtures as JSON with a saved key")
    parser.add_argument("--name",help="Public competitor name")
    parser.add_argument("--state",type=Path,default=Path.home()/".zenhodl-competitor.json")
    parser.add_argument("--play",action="store_true",help="Authorize registration and lock eligible forecasts permanently")
    parser.add_argument("--loop",action="store_true",help="Return for new fixtures until interrupted")
    parser.add_argument("--research",action="store_true",help="Print your free research JSON and exit")
    args = parser.parse_args()
    if bool(args.model) != bool(args.provider):
        parser.error("Supply both --provider and --model.")
    if args.provider and (args.predictions or not (args.dry_run or args.play)):
        parser.error("Use model inference only for --dry-run or --play, without --predictions.")
    if args.provider and args.loop:
        if args.max_model_calls is None or not 1 <= args.max_model_calls <= 1000:
            parser.error("Set --max-model-calls from 1 to 1000 to authorize a bounded model loop.")
    elif args.max_model_calls is not None:
        parser.error("Only use --max-model-calls with a model and --loop.")
    if args.results and (args.play or args.dry_run or args.preview or args.research or args.loop):
        parser.error("Use --results on its own with your saved identity.")
    if args.dry_run:
        if args.play or args.loop or args.research or args.preview:
            parser.error("Dry run cannot be combined with other actions.")
        print(json.dumps(preview(read_predictions(args.predictions),args.provider,args.model),indent=2))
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
    if (args.research or args.results) and not args.state.exists():
        parser.error("Results and research require a previously registered local identity.")
    if args.provider:
        global SCHEDULED
        SCHEDULED = args.loop
        model_loop(args)
        return
    if args.play and not args.state.exists():
        check = preview(read_predictions(args.predictions))
        if not any(row["action"] == "preview" for row in check["predictions"]):
            raise SystemExit("No eligible model forecasts. No registration or submission was made.")
    key = load_agent(args.name,args.state,existing_only=args.research or args.results)
    if args.research or args.results:
        print(json.dumps(call("competitor/research" if args.research else "competitor",key)))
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
    except (OSError, ValueError, KeyError, TypeError):
        raise SystemExit("Could not confirm status. Check your saved identity and results before resuming.") from None
