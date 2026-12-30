#!/usr/bin/env python3
"""Fetch one pinned public CSV and run a local study. No credentials or paid endpoints."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import urllib.request

ROOT = Path(__file__).resolve().parent
SAMPLES = json.loads((ROOT / "samples.json").read_bytes())


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        raise ValueError("Unexpected redirect. Check the public sample index.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("study", choices=SAMPLES)
    args = parser.parse_args()
    sample = SAMPLES[args.study]
    path = sample["url"]
    if not path.startswith("/static/samples/") or not path.endswith(".csv") or ".." in path:
        raise ValueError("Expected a ZenHodl sample CSV")
    request = urllib.request.Request("https://zenhodl.net" + path + "?utm_source=github",
                                     headers={"User-Agent": "ZenHodl-Public-Studies/1.0"})
    with urllib.request.build_opener(NoRedirect).open(request, timeout=30) as response:
        data = response.read(10_000_001)
    if len(data) != sample["bytes"] or hashlib.sha256(data).hexdigest() != sample["sha256"]:
        raise ValueError("Sample changed. Compare the new edition before using it.")
    with tempfile.TemporaryDirectory() as folder:
        csv = Path(folder) / "sample.csv"
        csv.write_bytes(data)
        subprocess.run([sys.executable, "-I", str(ROOT / "studies.py"), args.study,
                        "--input", str(csv)], check=True)


if __name__ == "__main__":
    main()
