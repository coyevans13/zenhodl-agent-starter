#!/usr/bin/env python3
"""Reproduce the ZenHodl MLB repeat study offline with a free CSV or reviewed ZIP."""
import argparse
import csv
from decimal import Decimal
from hashlib import sha256
import io
import json
from pathlib import Path
from zipfile import BadZipFile, ZipFile

SKU = "mlb_matched_tryout"
ZIP_SHA = "45c02e324c586ce5aedfbbca8258bb9666de7056687b69d9f24b3a9e8a7da65b"
CSV_SHA = "1e8ac941e2b974c6aa5bcd8a3d801aba2a68a3bf54203f19889668e90128e717"
FIELDS = ("date", "game", "team", "ts", "poly_bid", "poly_ask", "kalshi_yes_bid", "kalshi_yes_ask")
RULE = ("Group by game date, matchup and team. Sort by capture time. For each bid-to-ask gap "
        "strictly above 2 cents, check only the immediate next observation. Require a delay "
        "greater than zero and at most 60 seconds, another gap above 2 cents, and the same "
        "venue quoting the higher bid against the other venue’s ask.")
LIMITS = ("Repeated observations may overlap. This does not establish continuous persistence, "
          "freshness, simultaneous prices, fills or profit. The nearest quote can be up to "
          "30 seconds later. Captures can be stale or postgame. Outcomes are unused.")


def analyze(rows):
    groups = {}
    midpoints = 0
    for row in rows:
        key = tuple(str(row[f]) for f in FIELDS[:3])
        stamp, pb, pa, kb, ka = [Decimal(str(row[f])) for f in FIELDS[3:]]
        if not stamp.is_finite() or not (0 <= pb <= pa <= 1 and 0 <= kb <= ka <= 1):
            raise ValueError("Invalid quote")
        # Match mlb_spreads.py rounding at the binary64 boundary.
        midpoints += round(abs(pb+pa-kb-ka)*50, 8) > 2
        above = round(max(pb-ka, kb-pa)*100, 8) > 2
        direction = (1 if pb > ka else -1) if above else 0
        groups.setdefault(key, []).append((stamp, direction))
    if not groups:
        raise ValueError("No observations")
    eligible = hits = still = repeat = 0
    repeated_games = set()
    for group, series in groups.items():
        series.sort(key=lambda pair: pair[0])
        for index, (stamp, direction) in enumerate(series):
            if not direction:
                continue
            hits += 1
            if index + 1 == len(series):
                continue
            later, other = series[index+1]
            if 0 < later - stamp <= 60:
                eligible += 1
                still += bool(other)
                if direction == other:
                    repeat += 1
                    repeated_games.add(group[:2])
    return dict(observations=sum(map(len, groups.values())), dated_games=len({k[:2] for k in groups}),
                midpoint_above=midpoints, bid_ask_above=hits, eligible_next=eligible,
                no_eligible_next=hits-eligible, still_above=still, reversed_direction=still-repeat,
                same_direction=repeat, games_with_repeats=len(repeated_games),
                pct_of_initial=round(100*repeat/hits, 2) if hits else None)


def sample(raw):
    if sha256(raw).hexdigest() != CSV_SHA:
        raise ValueError("Sample changed")
    return analyze(csv.DictReader(io.StringIO(raw.decode("utf-8-sig"))))


def purchased(path):
    from pyarrow.parquet import ParquetFile
    with path.open("rb") as handle:
        raw = handle.read(1_000_001)
    if len(raw) >= 1_000_001:
        raise ValueError("Unexpected archive length")
    with ZipFile(io.BytesIO(raw)) as z:
        # The personalized comment changes the digest. Never alter the original.
        if sha256(raw[:-len(z.comment)-2] + bytes(2)).hexdigest() != ZIP_SHA:
            raise ValueError("Archive edition changed")
        manifest = json.loads(z.read(SKU + "/MANIFEST.json"))
        if manifest["product_id"] != SKU:
            raise ValueError("Product mismatch")
        rows = []
        for entry in manifest["files"]:
            body = z.read(SKU + "/" + entry["path"])
            if len(body) != entry["bytes"] or sha256(body).hexdigest() != entry["sha256"]:
                raise ValueError("Member changed")
            if entry["path"].endswith(".parquet"):
                rows.extend(ParquetFile(io.BytesIO(body)).read(columns=list(FIELDS)).to_pylist())
        result = analyze(rows)
        if (result["observations"] != manifest["coverage"]["rows"] or
                result["dated_games"] != manifest["coverage"]["dated_games"]):
            raise ValueError("Incomplete archive")
        return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--sample", type=Path, default=Path("mlb_ari_min.csv"))
    source.add_argument("--zip", type=Path, help="Original 28-game ZIP. Requires PyArrow.")
    args = parser.parse_args()
    try:
        result = purchased(args.zip) if args.zip else sample(args.sample.read_bytes())
        print(json.dumps(dict(rule=RULE, limitations=LIMITS, result=result), allow_nan=False, indent=2))
    except ImportError:
        parser.exit(1, "Install PyArrow locally to read the original ZIP.\n")
    except (OSError, TypeError, LookupError, ValueError, ArithmeticError, BadZipFile):
        parser.exit(1, "Check the file type, edition and integrity of your original download.\n")
