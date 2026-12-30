#!/usr/bin/env python3
"""Offline order inventory for ZenHodl buyer.py. Never signs, retries, fetches or displays secrets."""
import argparse
import json
import os
from pathlib import Path
import re
import stat

DEFAULT = Path.home()/".zenhodl-orders"


def inventory(folder, feed):
    # Untrusted public metadata must never determine which local files are opened.
    editions = {p['product_id']:p for p in feed["products"]}
    if not folder.exists():
        return []
    info=folder.lstat()
    if (os.name!="posix" or not stat.S_ISDIR(info.st_mode) or info.st_uid!=os.getuid()
            or info.st_mode & 0o077):
        raise ValueError("Use a private order directory")
    rows=[]
    for path in sorted(folder.glob("*.json")):
        product=path.stem
        if not re.fullmatch("[a-z0-9_]{1,80}",product):
            continue
        state=dict(product=product,order="check_locally",edition="unknown",
                   zip_present=False,included_downloads=None)
        rows.append(state)
        try:
            if not stat.S_ISREG(path.lstat().st_mode):
                continue
            with os.fdopen(os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK),"rb") as f:
                attrs=os.fstat(f.fileno())
                if (not stat.S_ISREG(attrs.st_mode) or attrs.st_uid!=os.getuid()
                        or attrs.st_mode & 0o077 or attrs.st_size>262144):
                    continue
                order=json.loads(f.read(262145))
            if order.get("id")!=product or not re.fullmatch("[a-f0-9]{64}",order["stored"]):
                continue
            target=path.with_suffix(".zip")
            state["zip_present"]=not target.is_symlink() and target.is_file()
            state["order"]=("receipt_saved" if order.get("receipt",{}).get("success") is True
                            and order.get("tx") else "reconcile_before_retry")
            current=editions.get(product)
            if current and current["current"].get("sha256"):
                state["edition"]="same" if current["current"]["sha256"]==order["stored"] else "different"
                state["included_downloads"]=len(current["supplements"])
        except (ValueError,KeyError,AttributeError,OSError,TypeError):
            continue
    return rows


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("feed",type=Path,help="Saved /research/updates.json")
    parser.add_argument("--folder",type=Path,default=DEFAULT)
    args=parser.parse_args()
    print(json.dumps(inventory(args.folder,json.loads(args.feed.read_bytes())),indent=2))
