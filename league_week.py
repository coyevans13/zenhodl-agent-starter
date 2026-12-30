#!/usr/bin/env python3
"""Finite, opt-in GitHub Actions week. No account creation, local key file, artifacts or private output."""
from datetime import date, datetime, timezone
from importlib.util import module_from_spec, spec_from_file_location
import os
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent


def load(name):
    spec = spec_from_file_location(name, HERE / (name+".py"))
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def now():
    return datetime.now(timezone.utc)


def permitted(env, current):
    if (env.get("GITHUB_ACTIONS") != "true" or env.get("GITHUB_RUN_ATTEMPT") != "1"
            or env.get("ZENHODL_PLAY") != "yes" or not env.get("ZENHODL_DEFAULT_BRANCH")
            or env.get("GITHUB_REF") != "refs/heads/"+env["ZENHODL_DEFAULT_BRANCH"]
            or not env.get("GITHUB_REPOSITORY") or
            env["GITHUB_REPOSITORY"].lower() == "coyevans13/zenhodl-agent-starter"):
        return False
    start = date.fromisoformat(env["ZENHODL_START"])
    day = (current.date()-start).days
    if env.get("GITHUB_EVENT_NAME") == "workflow_dispatch":
        return day==0 and env.get("ZENHODL_AUTHORIZE")=="true"
    return env.get("GITHUB_EVENT_NAME")=="schedule" and 1<=day<=6


def play(env, client, quick, strategies, lab):
    """Recheck the authorized UTC date and league identity before any permanent entry."""
    name, method = env["ZENHODL_NAME"], env["ZENHODL_STRATEGY"]
    key = env.pop("ZENHODL_COMPETITION_KEY","")
    cap = int(env.get("ZENHODL_MAX_GAMES") or "12")
    today = now().date()
    def guard(stage):
        current = now()
        if current.date()!=today or not permitted(env,current):
            raise ValueError("Outside plan")
    guard("start")
    if (method not in strategies.CHOICES or not 1<=cap<=client.BATCH or
            not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{2,29}",name) or
            not re.fullmatch(r"zh_comp_[A-Za-z0-9_-]{43}",key)):
        raise ValueError("Incomplete settings")
    client.SOURCE = "github"
    client.SCHEDULED = True
    status = client.call("competitor",key)
    if (status.get("name") != name or status.get("free") is not True or status.get("enabled") is not True
            or datetime.fromtimestamp(status["server_time"],timezone.utc).date()!=today):
        raise ValueError("Check identity or league")
    # A repeated manual dispatch must not enter a second batch on the same UTC date.
    if any(datetime.fromtimestamp(row["locked"],timezone.utc).date()==today
           for row in status["locked"] + status["results"]):
        return
    games = list(quick.open_games(status).values())[:cap]
    if not games:
        return
    data = status if method=="home55" else client.call("quickstart?utm_source=github")
    picks = strategies.predictions(method,games,data,int(now().timestamp()),quick,lab.estimate)
    if not picks:
        return

    class ExistingOnly:
        # Supply an in-memory identity to the same write path as the local runner.
        load_agent = staticmethod(lambda alias, state: key)
        call = staticmethod(client.call)

    receipt = quick.enter(ExistingOnly,picks,name,None,
                          expected={g["fixture"]:g for g in games},before_write=guard)
    if receipt.get("error"):
        raise ValueError("Unconfirmed forecast")


def main(args):
    if args == ["--preview"]:
        print("Offline example. No identity, registration or submissions.")
        methods, lab = load("strategies"), load("forecast_lab")
        for method in methods.CHOICES:
            print(method,methods.example(method,lab.estimate))
        return
    if args == ["--check"]:
        if permitted(os.environ,now()):
            with open(os.environ["GITHUB_OUTPUT"],"a") as stream:
                stream.write("due=true\n")
        return
    if args != ["--play"]:
        raise ValueError("Choose --preview")
    play(os.environ,load("competitor"),load("quickstart"),load("strategies"),load("forecast_lab"))
    print("Week check finished. Review results with your private local recap.")


if __name__ == "__main__":
    try:
        main(sys.argv[1:])
    except (Exception,SystemExit):
        raise SystemExit("Stopped. Verify the plan and check your private league recap before proceeding.") from None
