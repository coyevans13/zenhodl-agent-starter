#!/usr/bin/env python3
"""Offline rehearsal using imaginary funds and a previously downloaded free ZenHodl ZIP."""
import argparse
from decimal import Decimal
from hashlib import sha256
import json
from pathlib import Path
import re

# Substituted when this file is served alongside the verified project.
SAMPLE_SHA = "8787ba1195d3625620f59c7464c2a3c8249dac9fb3aac0a4986505e3a3683937"
SAMPLE_BYTES = int("16262") if "16262".isdigit() else 0
COST = 9_000_000
CAP = 5_000_000


def amount(value):
    if not re.fullmatch(r"[0-9]{1,8}(?:[.][0-9]{1,6})?", value):
        raise argparse.ArgumentTypeError("Use positive simulated amounts with up to six decimals.")
    return int(Decimal(value) * 1_000_000)


def run(path, funds, limit, client):
    order = dict(simulated=True, order="practice-mlb", paid=False, signed=False, authorized=False,
                 product_id="mlb_matched_tryout", simulated_amount_atomic=COST,
                 actual_cost_atomic=0, starting_atomic=funds, remaining_atomic=funds,
                 verified=False, delivery="free_sample_only", client=client)
    if client == "coinbase-agents" and COST > CAP:
        return dict(order, status="client_cap_exceeded")
    if min(funds, limit) < COST:
        return dict(order, status="insufficient_practice_funds_or_limit")
    try:
        with path.open("rb") as stream:
            raw = stream.read(SAMPLE_BYTES + 1)
    except OSError:
        return dict(order, status="sample_unavailable")
    if len(raw) != SAMPLE_BYTES or sha256(raw).hexdigest() != SAMPLE_SHA:
        return dict(order, status="sample_mismatch")
    return dict(order, remaining_atomic=funds-COST, verified=True, status="simulation_verified",
                sample_sha256=SAMPLE_SHA, sample_bytes=SAMPLE_BYTES)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--sample", type=Path, default=Path("zenhodl-mlb-spreads.zip"))
    parser.add_argument("--funds", type=amount, default="12")
    parser.add_argument("--limit", type=amount, default="9")
    parser.add_argument("--client", choices=("python", "node", "coinbase-agents"), default="python")
    args = parser.parse_args()
    receipt = run(args.sample, args.funds, args.limit, args.client)
    print(json.dumps(receipt, indent=2))
    raise SystemExit(0 if receipt["verified"] else 1)
