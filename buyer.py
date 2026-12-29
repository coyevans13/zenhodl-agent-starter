#!/usr/bin/env python3
"""ZenHodl archive buyer. Python 3.10+. No wallet is needed for preview or --quote.

For payment, install 'x402[evm,httpx,extensions]==2.16.0'. Use an encrypted
Ethereum keystore locally, or import purchase() with an owner-approved signer.
Keep the state folder private. A retry reuses the exact signed authorization.
"""
import argparse
import base64
from contextlib import contextmanager
import getpass
import hashlib
import json
import os
from pathlib import Path
import re
import sys
import tempfile
from urllib.error import HTTPError
from urllib.request import Request, build_opener, HTTPRedirectHandler, ProxyHandler
import zipfile
import uuid
import time

SITE = "https://zenhodl.net"
SOURCE = "github"
BASE = "eip155:8453"
USDC = "0x833589fcd6edb6e08f4c7c32d4f71b54bda02913"
MERCHANT = "0xc6fce47141c58acbfce51ddeb06319b57e36314d"
DEFAULT = Path.home()/".zenhodl-orders"
REF = r"[a-zA-Z0-9_-]{24}"
HASH = r"[a-fA-F0-9]{64}"


def require(ok, text):
    if not ok:
        raise ValueError(text)


def product(sku):
    require(re.fullmatch(r"[a-z0-9_]{1,80}",sku), "Invalid product")
    return SITE+"/buy/"+sku


class Direct(HTTPRedirectHandler):
    def redirect_request(self,*args):
        return None


@contextmanager
def request(url, headers):
    req = Request(url, headers={"User-Agent":"ZenHodl-Archive-Client/1.1", "X-ZenHodl-Source":SOURCE, **headers})
    try:
        res = build_opener(ProxyHandler({}), Direct()).open(req, timeout=100)
    except HTTPError as err:
        res = err
    with res:
        yield res


def decode(value):
    return json.loads(base64.b64decode(value, validate=True))


def inspect(sku, *, quote=False, buying=False):
    url = product(sku)
    with request(SITE+"/agents/x402/preview/"+sku,{}) as res:
        require(res.status==200, "Preview unavailable")
        sample = json.loads(res.read(256000))
        require(sample["id"]==sku and sample["free"] is True, "Unexpected preview")
        preview = res.headers.get("X-ZenHodl-Preview","")
    if not quote and not buying:
        return sample
    offer = sample["quote"]
    require(sample["open"] and offer and offer["url"]==url and offer["method"]=="GET"
            and offer["currency"]=="USDC", "Purchases unavailable")
    headers = {"X-ZenHodl-Intent":"checkout" if buying else "sample-quote"}
    if re.fullmatch(REF,preview):
        headers["X-ZenHodl-Preview"] = preview
    with request(url,headers) as res:
        require(res.status==402, "Expected an unsigned quote")
        doc = decode(res.headers["Payment-Required"])
        ref = res.headers.get("X-ZenHodl-Quote","")
    require(doc["x402Version"]==2 and doc["resource"]["url"]==url
            and doc["resource"]["mimeType"]=="application/zip" and len(doc["accepts"])==1,
            "Unexpected archive offer")
    term = doc["accepts"][0]
    require(term["scheme"]=="exact" and term["network"]==BASE and term["asset"].lower()==USDC
            and term["payTo"].lower()==MERCHANT and term["maxTimeoutSeconds"]==120
            and term["extra"]=={"name":"USD Coin","version":"2"}
            and re.fullmatch(r"[1-9][0-9]*",term["amount"]) and term["amount"]==offer["amount_atomic"]
            and re.fullmatch(HASH,offer["stored_sha256"] or ""), "Unexpected USDC terms or edition")
    if not buying:
        return dict(id=sku, terms=term, license=sample["license"], stored_sha256=offer["stored_sha256"])
    return doc,ref,offer["stored_sha256"]


def location(folder,sku):
    product(sku)
    folder = Path(folder)
    folder.mkdir(mode=0o700,parents=True,exist_ok=True)
    require(os.name=="posix" and not folder.is_symlink() and folder.stat().st_mode & 0o077==0
            and folder.stat().st_uid==os.getuid(), "Use a private directory owned by this user (0700)")
    return folder/(sku+".json")


def persist(state,order):
    with tempfile.NamedTemporaryFile(dir=state.parent,delete=False) as tmp:
        tmp.write(json.dumps(order).encode())
        tmp.flush()
        os.fsync(tmp.fileno())
    os.replace(tmp.name,state)
    fd = os.open(state.parent,os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def purchase(sku, *, exact_atomic, signer, folder=DEFAULT):
    """One approved purchase for this SKU and directory. Pin exact_atomic in owner policy."""
    from x402 import x402ClientSync
    from x402.http import encode_payment_signature_header
    from x402.mechanisms.evm.exact import register_exact_evm_client
    from x402.schemas import PaymentRequired
    def authorize(doc, idempotency_key):
        client = register_exact_evm_client(x402ClientSync(),signer)
        payload = client.create_payment_payload(PaymentRequired.model_validate(doc))
        return encode_payment_signature_header(payload)
    return purchase_with_wallet(sku, exact_atomic=exact_atomic, payer=signer.address,
                                authorize=authorize, folder=folder)


def purchase_with_wallet(sku, *, exact_atomic, payer, authorize, folder=DEFAULT):
    """For an approved x402 v2 wallet. The callback receives (challenge, idempotency_key).

    Return the base64 PAYMENT-SIGNATURE value only. Do not send the request from
    the wallet. The owner must pin the SKU, address, price, folder and budget.
    """
    state = location(folder,sku)
    if state.exists() or state.with_suffix(".zip").exists():
        raise FileExistsError()
    require(re.fullmatch("0x[0-9a-fA-F]{40}",payer) and int(payer,16), "Invalid payer")
    require(payer.lower()!=MERCHANT, "Seller wallet cannot buy")
    doc,ref,stored = inspect(sku,buying=True)
    term = doc["accepts"][0]
    amount = term["amount"]
    require(type(exact_atomic) is int and str(exact_atomic)==amount, "Price differs from approval")
    # Persist a unique key before any wallet call. An uncertain outcome keeps the order locked.
    fd = os.open(state,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
    os.close(fd)
    order = dict(id=sku, ref=ref, payer=payer.lower(), amount=amount, stored=stored,
                 idempotency_key=str(uuid.uuid4()))
    persist(state,order)
    signature = authorize(json.loads(json.dumps(doc)), order["idempotency_key"])
    require(isinstance(signature,str) and 1 <= len(signature) <= 65536, "Expected one payment header")
    signed = decode(signature)
    require(signed["x402Version"]==2 and signed["accepted"]==term
            and signed.get("resource",{}).get("url")==product(sku), "Wallet changed payment terms")
    auth = signed["payload"]["authorization"]
    now = int(time.time())
    require(auth["from"].lower()==order["payer"] and auth["to"].lower()==MERCHANT
            and str(auth["value"])==amount and re.fullmatch("0x"+HASH,auth["nonce"])
            and 0 <= int(auth["validAfter"]) <= now < int(auth["validBefore"]) <= now+120,
            "Unexpected wallet authorization")
    order["signature"] = signature
    persist(state,order)
    return deliver(state,order)


def _wallet_pipe(doc, idempotency_key):
    require(not sys.stdin.isatty() and not sys.stdout.isatty(), "Use the wallet adapter")
    print(json.dumps(dict(challenge=doc, idempotency_key=idempotency_key)), flush=True)
    line = sys.stdin.buffer.readline(65538)
    require(line.endswith(b"\n"), "Missing wallet response")
    return line[:-1].decode("ascii")



def retry(sku, *, folder=DEFAULT):
    state = location(folder,sku)
    require(not state.is_symlink() and state.stat().st_mode & 0o077==0, "Insecure order state")
    order = json.loads(state.read_bytes())
    require(order["id"]==sku, "Wrong order state")
    require(order.get("signature"), "Wallet outcome pending. Reconcile with the original idempotency key.")
    return deliver(state,order)


def deliver(state,order):
    url = product(order["id"])
    target = state.with_suffix(".zip")
    require(not target.exists(), "ZIP already saved")
    headers = {"Payment-Signature":order["signature"]}
    if re.fullmatch(REF,order["ref"]):
        headers["X-ZenHodl-Quote"] = order["ref"]
    if order.get("token"):
        headers["X-ZenHodl-Download-Token"] = order["token"]
    with request(url,headers) as res:
        token = res.headers.get("X-ZenHodl-Download-Token")
        if token:
            order["token"]=token
            persist(state,order)
        require(res.status==200 and order.get("token"), "Check order status before retrying")
        receipt = decode(res.headers["Payment-Response"])
        tx = receipt["transaction"]
        require(receipt["success"] is True and receipt["network"]==BASE and re.fullmatch("0x"+HASH,tx)
                and int(tx,16)>0 and receipt.get("payer",order["payer"]).lower()==order["payer"]
                and str(receipt.get("amount",order["amount"]))==order["amount"]
                and order.get("tx",tx)==tx, "Unexpected receipt")
        order.update(receipt=receipt,tx=tx)
        persist(state,order)
        require(res.headers["Content-Type"].split(";")[0]=="application/zip"
                and res.headers["X-ZenHodl-Stored-SHA256"]==order["stored"],"Unexpected archive")
        digest = hashlib.sha256()
        with tempfile.NamedTemporaryFile(dir=state.parent) as tmp:
            while block := res.read(1024*1024):
                tmp.write(block)
                digest.update(block)
            require(tmp.tell()==int(res.headers["Content-Length"])
                    and digest.hexdigest()==res.headers["X-ZenHodl-Delivered-SHA256"], "Incomplete download")
            tmp.flush()
            with zipfile.ZipFile(tmp) as archive:
                comment = archive.comment.lower()
                require(order["payer"].encode() in comment and tx.lower().encode() in comment,
                        "Watermark does not match receipt")
            # The published original has a zero-length ZIP comment.
            tmp.seek(-len(comment)-2,2)
            left = tmp.tell()
            tmp.seek(0)
            source = hashlib.sha256()
            while left:
                chunk = tmp.read(min(left,1024*1024))
                require(chunk, "Truncated file")
                source.update(chunk)
                left -= len(chunk)
            source.update(bytes(2))
            require(source.hexdigest()==order["stored"],"Original archive mismatch")
            os.fsync(tmp.fileno())
            os.link(tmp.name,target)
    return dict(file=str(target), receipt=str(state), sha256=digest.hexdigest())


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("sku")
    group = p.add_mutually_exclusive_group()
    group.add_argument("--quote",action="store_true")
    group.add_argument("--retry",action="store_true",help="Resend a saved authorization without signing")
    group.add_argument("--pay-usdc",metavar="EXACT",help="Authorize exactly this many USDC once")
    wallet = p.add_mutually_exclusive_group()
    wallet.add_argument("--keystore",type=Path,help="Local encrypted Ethereum keystore file")
    wallet.add_argument("--wallet-stdio",metavar="PAYER",help="For the local wallet.ts adapter only")
    p.add_argument("--folder",type=Path,default=DEFAULT)
    args=p.parse_args()
    if (args.keystore is not None or args.wallet_stdio is not None)!=(args.pay_usdc is not None):
        p.error("Use --pay-usdc with one wallet")
    if args.pay_usdc is not None:
        from decimal import Decimal
        require(re.fullmatch(r"[0-9]{1,8}(?:[.][0-9]{1,6})?",args.pay_usdc),"Invalid amount")
        atomic = int(Decimal(args.pay_usdc)*1000000)
        if args.wallet_stdio is not None:
            result=purchase_with_wallet(args.sku, exact_atomic=atomic, payer=args.wallet_stdio,
                                        authorize=_wallet_pipe, folder=args.folder)
        else:
            from eth_account import Account
            require(sys.stdin.isatty(),"Use the signer API for unattended orders")
            key=Account.decrypt(args.keystore.read_text(),getpass.getpass("Keystore password: "))
            result=purchase(args.sku,exact_atomic=atomic,signer=Account.from_key(key),folder=args.folder)
    elif args.retry:
        result=retry(args.sku,folder=args.folder)
    else:
        result=inspect(args.sku,quote=args.quote)
    print(json.dumps(result,indent=2))


if __name__=="__main__":
    try:
        main()
    except FileExistsError:
        sys.exit("An order already exists. Check its receipt and ZIP. Use --retry only for recovery.")
    except Exception as exc:
        sys.exit(f"Stopped ({type(exc).__name__}). Check the offer, local order and receipt. Do not sign again if payment is uncertain.")
