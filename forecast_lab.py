#!/usr/bin/env python3
"""Compare your own NBA picks with a teaching model. Reads only. No registration or submission."""
import argparse
import importlib.util
import json
from pathlib import Path
import time

HERE = Path(__file__).resolve().parent
WINDOWS = (6, 10, 20)


def load(name):
    spec = importlib.util.spec_from_file_location(name, HERE / (name+".py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def estimate(lab, game, window, now):
    """Recent form, regressed toward an even record. No price or player input."""
    if lab.get("available") is not True or window not in WINDOWS:
        return None
    try:
        n,wins = lab["games"],lab["home_wins"]
        stamp,latest = lab["collected"],lab["latest_tip"]
        h,a = [lab["teams"][game[side]][str(window)] for side in ("home","away")]
        if (any(type(v) is not int for v in (n,wins,stamp,latest,h,a))
                or n<60 or not 0<=wins<=n or not 0<=h<=window or not 0<=a<=window
                or not 0<latest<=stamp-43200 or not now-600<=stamp<=now<game["deadline"]<=game["tip"]-900):
            return None
    except (TypeError,KeyError):
        return None
    home_odds = (wins+5)/(n-wins+5)
    strength = ((h+5)/(window-h+5)) / ((a+5)/(window-a+5))
    odds = home_odds * strength**0.5
    return round(100*odds/(1+odds),2)


def comparison(p, market):
    """Illustrative rating swing if this market percentage held until lock."""
    if p is None or market is None:
        return None
    return dict(gap_pp=round(p-market,3),
                if_home_wins=round(((100-market)**2-(100-p)**2)/100,2),
                if_away_wins=round((market**2-p**2)/100,2))


def review(data, values, window, now, quick):
    stamp = data["server_time"]
    if type(stamp) is not int or not stamp-30<=now<=stamp+600:
        raise ValueError("Stale kit")
    actual = max(stamp,now)
    lab = data.get("lab") or {}
    rows = []
    for f,g in quick.open_games(data).items():
        if actual>=g["deadline"]:
            continue
        quote = lab.get("market",{}).get(f,{})
        p = quote.get("home_percent")
        observed = quote.get("observed")
        if (type(p) not in (float,int) or not 0<p<100 or type(observed) is not int
                or not actual-600<=observed<=stamp or quote.get("source") not in ("Polymarket","Sportsbooks")):
            p = None
        example = estimate(lab,g,window,actual) if (lab.get("collected") or 0)<=stamp else None
        own = values.get(f)
        evidence = (dict(home_team_wins=lab["teams"][g["home"]][str(window)],
                         away_team_wins=lab["teams"][g["away"]][str(window)],games_per_team=window)
                    if example is not None else None)
        rows.append(dict(fixture=f,home=g["home"],away=g["away"],deadline=g["deadline"],
                         recent_form=evidence,example_home_percent=example,
                         your_home_percent=own,market_home_percent=p,
                         your_gap_to_example_pp=round(own-example,3) if own is not None and example is not None else None,
                         market_observed=observed if p is not None else None,
                         market_source=quote["source"] if p is not None else None,
                         example_vs_market=comparison(example,p), yours_vs_market=comparison(own,p)))
    n=sum(r["example_home_percent"] is not None for r in rows)
    history = ({k:lab[k] for k in ("games","home_wins","latest_tip","collected")} if n else None)
    return dict(mode="read_only_example",entered=False,server_time=stamp,window=window,
                history=history,examples=n,
                compared=sum(r["example_vs_market"] is not None for r in rows),
                unmatched_inputs=len(set(values)-{r["fixture"] for r in rows}),
                note="Illustrative points if the reference holds until lock. Null means unavailable or skipped. Use your own forecasts.",
                missing_history="Check a shorter window or refresh once fresh finals are available." if n<len(rows) else None,
                games=rows)


def main():
    cli = argparse.ArgumentParser(description=__doc__,allow_abbrev=False)
    cli.add_argument("--window",type=int,choices=WINDOWS,default=10,help="Recent finals per team")
    cli.add_argument("--refresh",action="store_true",help="Read a fresh public snapshot with one GET")
    cli.add_argument("--predictions",help="Own forecast map, or - for stdin. Defaults to picks.json if present.")
    args = cli.parse_args()
    quick,client = load("quickstart"),load("competitor")
    default = HERE / "picks.json"
    # A source checkout need not include a dated predictions file.
    values = {} if args.predictions is None and not default.exists() else quick.predictions(
        client, default if args.predictions is None else args.predictions)
    data = (client.call("quickstart?utm_source=github") if args.refresh
            else json.loads((HERE / "fixtures.json").read_text(encoding="utf-8")))
    print(json.dumps(review(data,values,args.window,int(time.time()),quick),indent=2,allow_nan=False))


if __name__=="__main__":
    try:
        main()
    except (OSError,KeyError,TypeError,ValueError,AttributeError,RecursionError):
        raise SystemExit("Check the prediction map and clock. For an old kit, run with --refresh. No picks sent.") from None
