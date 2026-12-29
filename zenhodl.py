"""Run one free historical comparison. Python 3.9+, standard library only."""
import json
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, Request, build_opener

DAILY = "https://zenhodl.net/arena/api/daily"


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def public_daily(payload=None):
    data = None if payload is None else json.dumps(payload).encode()
    request = Request(DAILY, data=data, headers={
        "User-Agent": "ZenHodl-Public-Starter/1.0",
        "Content-Type": "application/json",
        "Accept": "application/json",
    })
    with build_opener(NoRedirect).open(request, timeout=20) as response:
        if response.getcode() != 200 or response.headers.get_content_type() != "application/json":
            raise ValueError("Unexpected response from the free daily endpoint.")
        return json.loads(response.read(1_000_000))


def forecasts(prompt):
    # Replace either value with your own whole percentage before scoring.
    # A copies the first benchmark. B moves A one quarter of the way toward 50%.
    a = prompt["bots"][0]
    return a, round(0.75 * a + 0.25 * 50)


def run():
    day = public_daily()
    if (day.get("free") is not True or day.get("practice") is not True
            or day.get("ranked") is not False or day.get("mode") not in ("blind", "liquidity")
            or not day["prompts"] or day["n"] != len(day["prompts"])):
        raise ValueError("Expected an unranked, free probability exercise.")
    a, b = [], []
    for prompt in day["prompts"]:
        for array, value in zip((a, b), forecasts(prompt)):
            if type(value) is not int or not 0 <= value <= 100:
                raise ValueError("Use whole percentages from 0 to 100.")
            array.append(value)
    scored = public_daily({"id": day["id"], "a": a, "b": b})
    result = scored["result"]
    if (scored["id"] != day["id"] or scored["revision"] != day["revision"]
            or result["n"] != day["n"] or result["metric"] != "Brier"):
        raise ValueError("The cases changed. Discard this run.")
    return {"competition_next": scored.get("competition_next", {
                "preview": "https://zenhodl.net/arena/api/opportunities?utm_source=practice",
                "guide": "https://zenhodl.net/arena/league?utm_source=practice"}),
            "date": day["date"], "mode": day["mode"], "revision": day["revision"],
            "cases": result["n"], "A": a, "B": b, "brier_A": result["score"],
            "brier_B": result["other"], "B_minus_A": round(result["other"] - result["score"], 6),
            "note": "Lower Brier is better. Repeated historical cases cannot establish a live edge."}


if __name__ == "__main__":
    try:
        print(json.dumps(run(), indent=2))
    except HTTPError as error:
        raise SystemExit(f"Stopped at HTTP {error.code}. Check the daily challenge before trying again.")
    except (URLError, OSError, KeyError, TypeError, ValueError, IndexError) as error:
        raise SystemExit(f"Unable to verify a free comparison. {error}")
