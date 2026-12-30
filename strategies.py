"""Statistical league examples. No network, registration or submission functions."""
import json
from pathlib import Path

CHOICES = ("form10", "form6", "form20", "cautious", "bold", "home55")


def read_preset(path):
    with Path(path).open("rb") as stream:
        raw = stream.read(1025)
    if len(raw) > 1024:
        raise ValueError("Oversize preset")
    preset = json.loads(raw)
    if (not isinstance(preset, dict) or set(preset) != {"version","strategy","days","enabled"} or
            type(preset["version"]) is not int or preset["version"] != 1 or
            type(preset["days"]) is not int or preset["days"] not in (1,3,7) or
            preset["strategy"] not in CHOICES or preset["enabled"] is not False):
        raise ValueError("Invalid or enabled preset")
    return preset


def strategy_percent(strategy, game, lab, now, estimate):
    """Same rounding as the anonymous practice exercise. Prices here are pregame only."""
    if strategy not in CHOICES or not now < game["deadline"] <= game["tip"] - 900:
        return None
    if strategy == "home55":
        return 55
    if strategy.startswith("form"):
        return estimate(lab, game, int(strategy[4:]), now)
    quote = lab.get("market",{}).get(game["fixture"],{})
    price, observed = quote.get("home_percent"), quote.get("observed")
    if (type(price) not in (float,int) or not 0 < price < 100 or type(observed) is not int or
            not now-600 <= observed <= now or quote.get("source") not in ("Polymarket","Sportsbooks")):
        return None
    scale = 8 if strategy == "cautious" else 12
    rounded = int(price + .5)
    return max(2, min(98, (500 + (rounded-50)*scale + 5)//10))


def predictions(strategy, games, data, now, quick, estimate, *, limit=12):
    """Select up to the authorized number of valid predictions in fixture order."""
    if type(limit) is not int or not 1<=limit<=12:
        raise ValueError("Choose a daily limit from 1 to 12")
    stamp = data["server_time"]
    if type(stamp) is not int or not stamp-30 <= now <= stamp+600:
        raise ValueError("Stale league snapshot")
    fresh = quick.open_games(data)
    lab = data.get("lab") or {}
    result = {}
    for game in games:
        f = game["fixture"]
        g = fresh.get(f)
        if not g or (game["id"],game["deadline"]) != (g["id"],g["deadline"]):
            continue
        if strategy.startswith("form") and (lab.get("collected") or 0) > stamp:
            continue
        if strategy in ("cautious","bold") and (lab.get("market",{}).get(f,{}).get("observed") or 0) > stamp:
            continue
        p = strategy_percent(strategy, g, lab, max(stamp,now), estimate)
        if p is not None and 1 < p <= 100:
            result[f] = p
            if len(result)==limit:
                break
    return result


def example(strategy, estimate):
    """Offline demonstration only. Synthetic values are never used for a live entry."""
    now = 1800000000
    game = dict(home="AAA",away="BBB",fixture="example",deadline=now+2700,tip=now+3600)
    lab = dict(available=True, games=100, home_wins=54, collected=now, latest_tip=now-86400,
               teams={"AAA":{"6":4,"10":6,"20":12},"BBB":{"6":2,"10":4,"20":8}},
               market={"example":{"home_percent":60,"observed":now,"source":"Sportsbooks"}})
    return strategy_percent(strategy, game, lab, now, estimate)
