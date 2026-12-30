#!/usr/bin/env python3
"""Offline ZenHodl sample studies. No requests, credentials, orders or simulated profits."""
import argparse
import csv
from decimal import Decimal
from hashlib import sha256
import io
import json
import math
from pathlib import Path
from statistics import median

PROJECTS = {
    "mlb": ("mlb_matched_tryout", "MLB midpoint gaps", "mlb_ari_min.csv"),
    "esports": ("kalshi_esports_orderbook", "CS2 and LoL liquidity", "series/kalshi_esports_orderbook.csv"),
    "execution": ("kalshi_nba_orderbook", "NBA displayed execution cost", "series/kalshi_nba_orderbook.csv"),
    "outcomes": ("kalshi_settled_archive", "Forecast calibration", "kalshi_settled_sample.csv"),
    "maker": ("kalshi_micro_tryout", "Market maker inventory risk", "series/kalshi_micro_tryout.csv"),
}


def check(condition, detail):
    if not condition:
        raise ValueError(detail)


def metric(values):
    return dict(n=len(values), median=round(median(values), 6) if values else None)


def depth(rows, size):
    # Aggregate within a single contract and timestamp. Never carry stale levels forward.
    observations = {}
    for row in rows:
        level = int(row["level"])
        side, price, volume = row["side"], float(row["price_c"]), float(row["size"])
        tick, stamp = str(row["ticker"]), float(row["timestamp"])
        check(tick and math.isfinite(stamp) and side in ("bid", "ask") and level >= 0, "Invalid depth key")
        check(0 <= price <= 100 and math.isfinite(volume) and volume >= 0, "Invalid depth")
        if level >= 3:
            continue
        book = observations.setdefault((tick, stamp), {"bid": {}, "ask": {}})
        check(level not in book[side], "Duplicate level")
        book[side][level] = price, volume
    check(observations, "No depth observations")
    spreads, bid_sizes, ask_sizes, slippage, intervals, changes = [], [], [], [], [], []
    short = excluded = 0
    previous = {}
    tickers = set()
    for (tick, stamp), book in sorted(observations.items()):
        tickers.add(tick)
        bids, asks = book["bid"], book["ask"]
        if 0 not in bids or 0 not in asks or asks[0][0] < bids[0][0]:
            excluded += 1
            previous.pop(tick, None)
            continue
        bid, ask = bids[0][0], asks[0][0]
        spreads.append(ask-bid)
        bid_sizes.append(bids[0][1])
        ask_sizes.append(asks[0][1])
        mid = (bid+ask)/2
        if tick in previous:
            last, old_mid = previous[tick]
            intervals.append(stamp-last)
            changes.append(mid-old_mid)
        previous[tick] = stamp, mid
        left, cost = size, 0.0
        for i in range(3):
            if i not in asks:
                break
            price, capacity = asks[i]
            check(i==0 or price>=asks[i-1][0], "Unsorted asks")
            take = min(capacity, left)
            cost += take * price
            left -= take
            if left <= 1e-9:
                break
        if left > 1e-9:
            short += 1
        else:
            slippage.append(cost/size-ask)
    return dict(contracts=len(tickers), snapshots=len(observations), excluded_books=excluded,
                spread_cents=metric(spreads), best_bid_size=metric(bid_sizes), best_ask_size=metric(ask_sizes),
                requested_size=size, incomplete_sweeps=short, premium_over_ask_cents=metric(slippage),
                interval_seconds=metric(intervals), max_gap_seconds=max(intervals,default=None),
                midpoint_moves=len(changes), adverse_moves_long=sum(x<0 for x in changes),
                adverse_moves_short=sum(x>0 for x in changes),
                inventory_mark_change_cents=metric([x*size for x in changes]))


def analyze(project, rows, size=100, home=0.55):
    check(project in PROJECTS and rows, "Select a study and non-empty input")
    check(0 < size <= 1000000 and 0 <= home <= 1, "Invalid size or probability")
    if project == "mlb":
        gaps = []
        for row in rows:
            a, b = (Decimal(str(row[k])) for k in ("poly_mid","kalshi_mid"))
            check(0<=a<=1 and 0<=b<=1, "Invalid midpoint")
            gaps.append((abs(a-b)*100).quantize(Decimal("0.00000001")))
        return dict(snapshots=len(gaps), above_two_cents=sum(x>2 for x in gaps),
                    exactly_two_cents=sum(x==2 for x in gaps), median_gap_cents=float(median(gaps)))
    if project == "outcomes":
        seen, labels = set(), []
        for row in rows:
            key=str(row["game_id"])
            check(key and key not in seen, "Duplicate game or missing ID")
            seen.add(key)
            if str(row["settled"]).lower()!="true" or row["winner"] not in ("HOME","AWAY"):
                continue
            y=int(row["winner"]=="HOME")
            check(float(row["home_won"])==y, "Inconsistent settlement")
            labels.append(y)
        check(labels, "No usable settled home or away outcomes")
        rate=sum(labels)/len(labels)
        return dict(games=len(rows),eligible=len(labels),excluded=len(rows)-len(labels),
                    constant_forecast=home, home_rate=round(rate,6),
                    calibration_gap=round(home-rate,6),
                    brier=round(sum((home-y)**2 for y in labels)/len(labels),6))
    return depth(rows,size)


def read_csv(data):
    return list(csv.DictReader(io.StringIO(data.decode("utf-8-sig"))))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("study",choices=PROJECTS)
    parser.add_argument("--input",type=Path,help="CSV or single Parquet file for the same study")
    parser.add_argument("--size",type=int,default=100,help="Contracts in the sweep or hypothetical long inventory")
    parser.add_argument("--home",type=float,default=0.55,help="Constant home probability from 0 to 1")
    parser.add_argument("--ticker",help="Limit a depth file to one contract")
    args=parser.parse_args()
    root=Path(__file__).resolve().parent
    path=args.input or root/"sample.csv"
    if path.suffix.lower()==".parquet":
        from pyarrow.parquet import ParquetFile
        table=ParquetFile(path)
        check(table.metadata.num_rows<=2000000,"Select a smaller slice with DuckDB first")
        rows=table.read().to_pylist()
    else:
        raw=path.read_bytes()
        if not args.input:
            info=json.loads((root/"study.json").read_text())
            check(info["id"]==args.study and sha256(raw).hexdigest()==info["sample_sha256"],
                  "Use the matching unmodified sample and study name")
        rows=read_csv(raw)
    if args.ticker:
        rows=[x for x in rows if x.get("ticker")==args.ticker]
    print(json.dumps(analyze(args.study,rows,args.size,args.home),indent=2,allow_nan=False))


if __name__=="__main__":
    main()
