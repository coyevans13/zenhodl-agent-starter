"""From the unpacked kit run python3 -m integrations.langgraph_league --help."""
import argparse
import json
from pathlib import Path
from typing import TypedDict

from langgraph.graph import START, END, StateGraph
import competitor


class Slate(TypedDict, total=False):
    games: list
    picks: dict


def workflow(provider, model):
    # Graph state contains only public matchups and the model's forecasts.
    def discover(state):
        return {"games": competitor.open_batch(competitor.call("opportunities"), set())}

    def forecast(state):
        return {"picks": competitor.model_predictions(provider, model, state["games"])}

    graph = StateGraph(Slate)
    graph.add_node("discover", discover)
    graph.add_node("forecast", forecast)
    graph.add_edge(START, "discover")
    graph.add_edge("discover", "forecast")
    graph.add_edge("forecast", END)
    return graph.compile()


def main():
    parser = argparse.ArgumentParser(description="Create a prediction file. One inference at most, no registration or submission.")
    parser.add_argument("--provider", required=True, choices=competitor.PROVIDERS)
    parser.add_argument("--model", required=True)
    parser.add_argument("--out", type=Path, default=Path("picks.json"))
    args = parser.parse_args()
    if args.out.exists():
        parser.error("Choose a new output file.")
    result = workflow(args.provider, args.model).invoke({"games": []})
    with args.out.open("x", encoding="utf-8") as dest:
        json.dump(result["picks"], dest)
    print(len(result["picks"]), "forecasts saved. Review with competitor.py --dry-run --predictions", args.out)


if __name__ == "__main__":
    main()
