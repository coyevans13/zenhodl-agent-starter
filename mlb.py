#!/usr/bin/env python3
"""Compare Polymarket and Kalshi midpoints. No wallet, signatures or payments.

Default: download the free sample and catalog. --quote inspects one unsigned
price. Online requests include this starter's source and sample intent. --zip
checks a purchased MLB Tryout Tape locally and never contacts a service.
Add --csv to output per-game CSV instead of JSON. Python 3.10+.
"""
import argparse
import base64
import csv
from decimal import Decimal
import hashlib
import io
import json
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import build_opener, HTTPRedirectHandler, Request
import zipfile

SITE = "https://zenhodl.net"
SKU = "mlb_matched_tryout"
RESOURCE = SITE + "/buy/" + SKU
SOURCE = "github"
CSV_URL = SITE + "/static/samples/mlb_ari_min.csv"
CSV_SHA = "1e8ac941e2b974c6aa5bcd8a3d801aba2a68a3bf54203f19889668e90128e717"
ZIP_SHA = "45c02e324c586ce5aedfbbca8258bb9666de7056687b69d9f24b3a9e8a7da65b"
BASE_USDC = "0x833589fcd6edb6e08f4c7c32d4f71b54bda02913"
MERCHANT = "0xc6fce47141c58acbfce51ddeb06319b57e36314d"
LIMITS = ("Absolute midpoint gaps across all snapshots, including unresolved games. "
          "Exclude unresolved rows from outcome scoring. Nearest matches within 30 seconds "
          "may use later quotes and include post-game prices. No executable return is implied.")


def require(condition, message):
    if not condition:
        raise ValueError(message)


class Direct(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def get(url, *, quote=False):
    require(url in (SITE + "/.well-known/data-products.json",
                    CSV_URL, RESOURCE) and (url == RESOURCE) == quote, "Unexpected request")
    headers = {"User-Agent": "ZenHodl-MLB-Example/2.0", "X-ZenHodl-Source": SOURCE}
    if url != CSV_URL:
        headers["X-ZenHodl-Intent"] = "sample-quote" if quote else "mlb-sample"
    try:
        with build_opener(Direct).open(Request(url, headers=headers), timeout=20) as res:
            require(not quote and res.status == 200, "Unexpected HTTP success")
            data = res.read(4_000_001)
            require(len(data) <= 4_000_000, "Oversized response")
            return data
    except HTTPError as e:
        with e:
            if not quote or e.code != 402:
                raise
            return json.loads(base64.b64decode(e.headers["Payment-Required"], validate=True))


def summarize(rows, sha):
    buckets = {}
    for r in rows:
        key = (r["date"], r["game"])
        settled = {"True": True, "False": False}[str(r["settled"])]
        flag, gaps = buckets.setdefault(key, (settled, []))
        require(flag == settled, "Inconsistent outcome status")
        mids = [Decimal(str(r[k])) for k in ("poly_mid", "kalshi_mid")]
        require(all(x.is_finite() and 0 <= x <= 1 for x in mids), "Invalid midpoint")
        # Parquet doubles may represent an exact two-cent gap as 0.020000000000000018.
        gaps.append((abs(mids[0] - mids[1]) * 100).quantize(Decimal("0.00000001")))
    require(buckets, "Empty data")

    def stats(values):
        above = sum(x > 2 for x in values)
        return dict(snapshots=len(values), gap_over_two_cents=above,
                    gap_at_least_two_cents=sum(x >= 2 for x in values),
                    pct_over_two_cents=round(100 * above / len(values), 4),
                    mean_absolute_midpoint_gap_cents=float(round(sum(values) / len(values), 4)))

    games = [dict(date=d, game=g, settled=s, **stats(v)) for (d, g), (s, v) in sorted(buckets.items())]
    return dict(source_sha256=sha, dated_games=len(games), games=games, interpretation=LIMITS,
                games_with_gap_over_two_cents=sum(g["gap_over_two_cents"] > 0 for g in games),
                settled_rows=sum(g["snapshots"] for g in games if g["settled"]),
                **stats([x for _, values in buckets.values() for x in values]))


def describe_csv(data):
    require(hashlib.sha256(data).hexdigest() == CSV_SHA, "Free sample changed. Review it first.")
    return summarize(csv.DictReader(io.StringIO(data.decode("utf-8-sig"))), CSV_SHA)


def describe_archive(path):
    """Recheck the reviewed stored edition. Never extract, alter or upload the buyer's file."""
    with path.open("rb") as stream:
        raw = stream.read(1_000_001)
    require(len(raw) <= 1_000_000, "Wrong ZIP size")
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        # The buyer verifies the personalized watermark on delivery. For the original
        # hash, replace only the ZIP comment and its length with a zero length.
        stored = raw[:-len(archive.comment)-2] + bytes(2)
        require(hashlib.sha256(stored).hexdigest() == ZIP_SHA, "Incorrect archive or edition")
        manifest = archive.read(SKU + "/MANIFEST.json")
        doc = json.loads(manifest)
        require(doc["product_id"] == SKU, "Wrong SKU")
        from pyarrow.parquet import ParquetFile
        rows = []
        for item in doc["files"]:
            member = archive.read(SKU + "/" + item["path"])
            require(len(member) == item["bytes"] and hashlib.sha256(member).hexdigest() == item["sha256"],
                    "Member digest mismatch")
            if item["path"].endswith(".parquet"):
                cols = ["date", "game", "settled", "poly_mid", "kalshi_mid"]
                rows.extend(ParquetFile(io.BytesIO(member)).read(columns=cols).to_pylist())
    result = summarize(rows, ZIP_SHA)
    require(all(result[k] == doc["coverage"][k] for k in ("dated_games", "settled_rows"))
            and result["snapshots"] == doc["coverage"]["rows"], "Coverage mismatch")
    return result


def export_csv(study):
    out = io.StringIO()
    writer = csv.DictWriter(out, fieldnames=list(study["games"][0]) + ["source_sha256"])
    writer.writeheader()
    for row in study["games"]:
        writer.writerow(dict(row, source_sha256=study["source_sha256"]))
    return out.getvalue()


def check_quote(challenge):
    require(challenge.get("x402Version") == 2 and challenge["resource"]["url"] == RESOURCE,
            "Wrong x402 resource or version")
    terms, = challenge["accepts"]
    require(terms["scheme"] == "exact" and terms["network"] == "eip155:8453"
            and terms["asset"].lower() == BASE_USDC and terms["amount"] == "9000000"
            and terms["payTo"].lower() == MERCHANT, "Unexpected quote terms")
    return {"unsigned_http": 402, "price_usdc": 9, "network": "Base", "paid": False,
            "note": "Quote only. Use a separate authorized wallet for purchases."}


def mlb(quote=False):
    sample = describe_csv(get(CSV_URL))
    catalog = json.loads(get(SITE + "/.well-known/data-products.json"))
    item, = (r for r in catalog["products"] if r["product_id"] == SKU)
    m = item["archive_metadata"]["metrics"]
    require(all(m["settled_" + k] + m["unsettled_" + k] == m[t]
                for k, t in [("rows", "total_rows"), ("dated_games", "dated_games")]),
            "Archive totals do not reconcile")
    result = {"sample": sample, "archive_manifest": m, "product": SKU, "license": item["license_url"],
              "catalog": SITE + "/.well-known/data-products.json", "limits": LIMITS, "paid": False}
    available = (item.get("agent_purchase_status") == "open" and item.get("agent_buy_url") == RESOURCE
                 and item["price"] == {"currency": "USD", "amount_cents": 900})
    if available:
        result.update(price_usdc=9, inspect=SITE + "/agents/x402?utm_source=" + SOURCE + "#mlb-research",
                      buyer=SITE + "/agents/x402/buyer.py", wallet=SITE + "/agents/x402/wallet.ts")
    if quote:
        require(available, "Offer unavailable or changed")
        result["quote"] = check_quote(get(RESOURCE, quote=True))
    return result


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    mode = p.add_mutually_exclusive_group()
    mode.add_argument("--quote", action="store_true", help="Fetch one unsigned challenge, then stop.")
    mode.add_argument("--zip", type=Path, help="Local MLB Tryout Tape ZIP. Requires pyarrow.")
    p.add_argument("--csv", action="store_true", help="Print per-game rows to stdout.")
    args = p.parse_args()
    if args.csv and args.quote:
        p.error("Use --quote without --csv to read the offer.")
    try:
        result = describe_archive(args.zip) if args.zip else mlb(args.quote)
        if args.csv:
            print(export_csv(result if args.zip else result["sample"]), end="")
        else:
            print(json.dumps(result, indent=2))
    except ImportError:
        p.exit(1, "Install pyarrow to read a purchased ZIP locally.\n")
    except (OSError, ValueError, LookupError, TypeError, ArithmeticError, zipfile.BadZipFile) as err:
        p.exit(1, "Stopped without paying. " + type(err).__name__ + " " +
               (str(err) if type(err) is ValueError else "Check source availability and schema.") + "\n")
