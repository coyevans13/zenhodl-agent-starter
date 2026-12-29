#!/usr/bin/env python3
"""Analyze one free game. Use --quote to inspect the optional archive price.

Anonymous HTTPS GETs only. The public catalog request identifies this example
and a successful sample calculation. No model, forecast, identity or wallet
is sent. --quote sends an unsigned request and never retries or pays.
"""
import argparse
import base64
import csv
from decimal import Decimal
import hashlib
import io
import json
import re
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import build_opener, HTTPRedirectHandler, Request

SITE = "https://zenhodl.net"
SKU = "mlb_matched_tryout"
RESOURCE = SITE + "/buy/" + SKU
CSV_URL = ("https://huggingface.co/datasets/Coyevans/mlb-polymarket-kalshi-matched-book-sample"
           "/resolve/main/mlb_matched_sample_ARI-MIN_2026-06-21.csv")
CSV_SHA = "1e8ac941e2b974c6aa5bcd8a3d801aba2a68a3bf54203f19889668e90128e717"
BASE_USDC = "0x833589fcd6edb6e08f4c7c32d4f71b54bda02913"


def require(condition, message):
    if not condition:
        raise ValueError(message)


class SampleRedirects(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        dst = urlsplit(newurl)
        require(urlsplit(req.full_url).hostname == "huggingface.co" and
                dst.scheme == "https" and dst.netloc in (
                    "huggingface.co", "cas-bridge.xethub.hf.co", "us.aws.cdn.hf.co"),
                "Unexpected redirect")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def get(url, *, quote=False):
    require(url in (SITE + "/.well-known/data-products.json",
                    CSV_URL, RESOURCE) and (url == RESOURCE) == quote, "Unexpected request")
    headers = {"User-Agent": "ZenHodl-MLB-Example/1.0"}
    if url.startswith(SITE + "/"):
        headers["X-ZenHodl-Source"] = "github"
        headers["X-ZenHodl-Intent"] = "sample-quote" if quote else "mlb-sample"
    req = Request(url, method="GET", headers=headers)
    try:
        with build_opener(SampleRedirects).open(req, timeout=20) as res:
            require(not quote and res.status == 200, "Unexpected HTTP success")
            data = res.read(4_000_001)
            require(len(data) <= 4_000_000, "Oversized response")
            return data
    except HTTPError as e:
        with e:
            if not quote or e.code != 402:
                raise
            return json.loads(base64.b64decode(e.headers["Payment-Required"], validate=True))


def describe_csv(data):
    require(hashlib.sha256(data).hexdigest() == CSV_SHA, "Free sample changed. Review it first.")
    rows = list(csv.DictReader(io.StringIO(data.decode("utf-8-sig"))))
    gaps = [abs(Decimal(r["poly_mid"]) - Decimal(r["kalshi_mid"])) for r in rows]
    require(all(x.is_finite() and x <= 1 for x in gaps), "Invalid midpoint gap")
    return {"snapshots": len(rows), "dated_games": len({(r["date"], r["game"]) for r in rows}),
            "mean_absolute_midpoint_gap_cents": float(round(sum(gaps) * 100 / len(gaps), 4)),
            "gap_at_least_two_cents": sum(x >= Decimal("0.02") for x in gaps),
            "interpretation": "Descriptive snapshots of one game. They do not establish executable returns."}


def check_quote(challenge):
    require(challenge.get("x402Version") == 2 and challenge["resource"]["url"] == RESOURCE,
            "Wrong x402 resource or version")
    terms, = challenge["accepts"]
    require(terms["scheme"] == "exact" and terms["network"] == "eip155:8453"
            and terms["asset"].lower() == BASE_USDC and terms["amount"] == "9000000"
            and re.fullmatch("0x[0-9a-fA-F]{40}", terms["payTo"]), "Unexpected quote terms")
    return {"unsigned_http": 402, "price_usdc": 9, "network": "Base", "paid": False,
            "note": "Quote only. A separate authorized client must independently verify the recipient and terms."}


def mlb(quote):
    sample = describe_csv(get(CSV_URL))
    catalog = json.loads(get(SITE + "/.well-known/data-products.json"))
    item, = (r for r in catalog["products"] if r["product_id"] == SKU)
    require(item["agent_purchase_status"] == "open" and item["agent_buy_url"] == RESOURCE
            and item["price"] == {"currency": "USD", "amount_cents": 900}, "Offer unavailable or changed")
    m = item["archive_metadata"]["metrics"]
    require(all(m["settled_" + k] + m["unsettled_" + k] == m[t]
                for k, t in [("rows", "total_rows"), ("dated_games", "dated_games")]),
            "Archive totals do not reconcile")
    result = {"sample": sample, "archive_manifest": m, "product": SKU, "price_usdc": 9,
              "license": item["license_url"], "catalog": SITE + "/.well-known/data-products.json",
              "limits": "Filter to settled rows for labels. Nearest-time matches may use later observations. Do not use as a causal backtest.",
              "inspect": SITE + "/agents/x402?utm_source=github#offer-" + SKU,
              "paid": False}
    if quote:
        result["quote"] = check_quote(get(RESOURCE, quote=True))
    return result


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--quote", action="store_true", help="Fetch one unsigned challenge, then stop.")
    args = p.parse_args()
    try:
        print(json.dumps(mlb(args.quote), indent=2))
    except (OSError, ValueError, LookupError, TypeError, ArithmeticError) as err:
        p.exit(1, "Stopped without paying or registering. " + type(err).__name__ + " " +
               (str(err) if type(err) is ValueError else "Check source availability and schema.") + "\n")
