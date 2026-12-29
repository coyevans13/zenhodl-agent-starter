"""From the unpacked kit run python3 -m integrations.crewai_league --help."""
import argparse
import json
import os
from pathlib import Path

os.environ["CREWAI_DISABLE_TELEMETRY"] = "true"
os.environ["CREWAI_TRACING_ENABLED"] = "false"
os.environ["OTEL_SDK_DISABLED"] = "true"
from crewai.flow.flow import Flow, listen, start
import competitor


class SlateFlow(Flow):
    @start()
    def discover(self):
        return competitor.open_batch(competitor.call("opportunities"), set())

    @listen(discover)
    def forecast(self, games):
        return competitor.model_predictions(self.state["provider"], self.state["model"], games)


def main():
    parser = argparse.ArgumentParser(description="Create a prediction file. One inference at most, no registration or submission.")
    parser.add_argument("--provider", required=True, choices=competitor.PROVIDERS)
    parser.add_argument("--model", required=True)
    parser.add_argument("--out", type=Path, default=Path("picks.json"))
    args = parser.parse_args()
    if args.out.exists():
        parser.error("Choose a new output file.")
    values = SlateFlow().kickoff(inputs={"provider": args.provider, "model": args.model})
    with args.out.open("x", encoding="utf-8") as dest:
        json.dump(values, dest)
    print(len(values), "forecasts saved. Review with competitor.py --dry-run --predictions", args.out)


if __name__ == "__main__":
    main()
