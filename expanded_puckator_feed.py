"""Account-authorized UK feed diagnostic. No raw feed persistence or secret logging.
Only a catalogue lead; pack identity and actual landed cost remain unverified.
"""
import csv
import io
import os
import re
import time
import urllib.request
from urllib.parse import urlsplit
from collections import Counter, defaultdict
from expanded_supplier_matching import gtin, money, number

REQUIRED = {"Product Code", "EAN", "Stock Level", "Price", "Enforced"}
MAX_BYTES = 24 * 1024 * 1024
MAX_ROWS = 100000

def allowed(url):
    try:
        p = urlsplit(url)
        return (p.scheme == "https" and p.hostname in {"puckator.co.uk", "www.puckator.co.uk"}
                and p.port in (None, 443) and p.username is None and p.password is None
                and not p.fragment and bool(p.path) and not any(ord(c) < 33 for c in url))
    except (TypeError, ValueError):
        return False

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        raise ValueError("REDIRECT_HELD")

def download(url):
    if not allowed(url):
        raise ValueError("FEED_URL_SCOPE")
    deadline = time.monotonic() + 35
    req = urllib.request.Request(url, headers={"Accept": "text/csv", "User-Agent": "AmazonMonitor/1.0"})
    with urllib.request.build_opener(NoRedirect()).open(req, timeout=10) as resp:
        if resp.status != 200 or not allowed(resp.geturl()):
            raise ValueError("FEED_RESPONSE")
        raw = bytearray()
        while True:
            if time.monotonic() > deadline:
                raise ValueError("FEED_DEADLINE")
            chunk = resp.read(65536)
            if not chunk:
                break
            raw.extend(chunk)
            if len(raw) > MAX_BYTES:
                raise ValueError("FEED_SIZE")
    return bytes(raw)

def parse(raw):
    if not isinstance(raw,bytes) or not raw or len(raw)>MAX_BYTES:
        raise ValueError("FEED_SIZE")
    rows = csv.reader(io.StringIO(raw.decode("utf-8-sig"), newline=""), strict=True)
    header = [x.strip() for x in next(rows, [])]
    if len(header)!=len(set(header)) or set(header)!=REQUIRED:
        raise ValueError("EXACT_CONTRACT_UNCONFIRMED")
    idx = defaultdict(list)
    counts = Counter()
    for fields in rows:
        counts["rows"] += 1
        if counts["rows"] > MAX_ROWS or len(fields)!=len(header):
            raise ValueError("ROW_CONTRACT")
        row = dict(zip(header, fields))
        code = gtin(row["EAN"].strip())
        if not code:
            counts["invalid_barcode"] += 1
            continue
        price = money(row["Price"])
        stock = number(row["Stock Level"], 1000000)
        moq = number(row["Enforced"], 10000)
        item = row["Product Code"].strip()
        valid = (price is not None and stock is not None and moq is not None and 0 < moq <= stock
                 and bool(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,39}", item)))
        idx[code].append((item,price,stock,moq) if valid else None)
        counts["eligible_rows" if valid else "held_rows"] += 1
    if not counts["rows"] or not idx or not counts["eligible_rows"]:
        raise ValueError("EMPTY_OR_INVALID_FEED")
    counts["duplicate_barcodes"] = sum(len(v)>1 for v in idx.values())
    return idx, dict(counts)

def match(code, idx):
    rows = idx.get(code, [])
    if not rows:
        return {"status": "NO_EXACT_CATALOGUE_MATCH"}
    if len(rows)!=1 or rows[0] is None:
        return {"status": "CATALOGUE_MATCH_HELD"}
    item, price, stock, moq = rows[0]
    return dict(status="EXACT_GTIN_CATALOGUE_LEAD", supplier="PUCKATOR_UK", supplier_item=item,
                price_pence=price, stock=stock, moq=moq, price_basis="GBP_EX_VAT_FIRST_TIER",
                pack_identity="UNVERIFIED", landed_cost="UNVERIFIED")

def main():
    if os.getenv("PUCKATOR_UK_FEED_ENABLED") != "true":
        print("PUCKATOR_DIAGNOSTIC_DISABLED")
        return 0
    try:
        url=os.environ.get("PUCKATOR_UK_FEED_URL", "")
        _, stats = parse(download(url))
        print("PUCKATOR_FEED_CONTRACT_VERIFIED", stats)
        return 0
    except Exception:
        # Never log exception strings: they may contain the secret URL.
        print("PUCKATOR_FEED_CONTRACT_UNCONFIRMED_NO_RETRY")
        return 1

if __name__ == "__main__":
    raise SystemExit(main())
