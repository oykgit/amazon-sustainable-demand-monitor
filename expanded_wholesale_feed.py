"""Public supplier-published trade feed, no automatic orders or external ASIN sharing.

The provider publishes this feed for automated catalogue use. Read only the
fixed link; do not scrape its storefront, send credentials or transmit
marketplace identifiers. Raw feed data is never written to disk or logs.
"""
import csv
import io
import re
import urllib.request
from urllib.parse import urlsplit
from decimal import Decimal, InvalidOperation,ROUND_CEILING

FEED="https://dl.dropbox.com/s/4oo04lwcgg8m2f3/TradeStockFull.txt?dl=1"
PROVIDER="SOMETHING_DIFFERENT_WHOLESALE"
MAX_BYTES=24*1024*1024
MAX_ROWS=100000

def allowed(url):
    p=urlsplit(url)
    h=p.hostname or ""
    return (p.scheme=="https" and not p.username and not p.password and p.port in (None,443)
        and (h in ("dl.dropbox.com","www.dropbox.com","dropbox.com","dropboxusercontent.com")
             or h.endswith(".dropboxusercontent.com")))

class Redirect(urllib.request.HTTPRedirectHandler):
    max_redirections=3
    max_repeats=1
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        if not allowed(newurl):raise ValueError("FEED_REDIRECT_SCOPE")
        return super().redirect_request(req,fp,code,msg,headers,newurl)

def download(*,header_only=False,opener=None):
    if not allowed(FEED):raise ValueError("FEED_SCOPE")
    op=opener or urllib.request.build_opener(Redirect())
    headers={"User-Agent":"AmazonMonitor/1.0 supplier feed","Accept":"text/plain,text/tab-separated-values,application/octet-stream"}
    if header_only:headers["Range"]="bytes=0-65535"
    with op.open(urllib.request.Request(FEED,headers=headers),timeout=30) as resp:
        if resp.status not in ((200,206) if header_only else (200,)) or not allowed(resp.geturl()):
            raise ValueError("FEED_RESPONSE")
        raw=resp.read(65536 if header_only else MAX_BYTES+1)
    if not raw or len(raw)>MAX_BYTES:raise ValueError("FEED_SIZE")
    return raw

def header(raw):
    # Decode just the first line; a byte range may cut the last Unicode byte.
    b=raw.split(b"\n",1)[0].rstrip(b"\r")
    if len(b)>10000:raise ValueError("HEADER_SIZE")
    text=b.decode("utf-8-sig")
    delimiter="\t" if "\t" in text else ","
    names=next(csv.reader([text],delimiter=delimiter))
    if (len(names)<5 or len(names)>150 or len(set(names))!=len(names)
            or any(not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9 _()/%&.\-]{0,80}",x.strip()) for x in names)):
        raise ValueError("FEED_HEADER")
    # Require recognizable catalogue headers before displaying column names.
    normalized={"".join(c for c in x.lower() if c.isalnum()) for x in names}
    if not any("barcode" in x or "ean"==x or "gtin"==x for x in normalized) or not any("price" in x or "cost" in x for x in normalized):
        raise ValueError("UNRECOGNIZED_CATALOGUE_HEADER")
    return names,delimiter

if __name__=="__main__":
    try:
        cols,delimiter=header(download(header_only=True))
        print("SUPPLIER_FEED_HEADER_VERIFIED")
        print("delimiter:", "TSV" if delimiter=="\t" else "CSV")
        print("columns:", " | ".join(cols))
    except Exception as exc:
        # Never print a network response, URL credentials, product data or stack trace.
        known={"FEED_REDIRECT_SCOPE","FEED_SCOPE","FEED_RESPONSE","FEED_SIZE","HEADER_SIZE","FEED_HEADER","UNRECOGNIZED_CATALOGUE_HEADER"}
        reason=str(exc) if type(exc) is ValueError and str(exc) in known else type(exc).__name__
        print("SUPPLIER_FEED_CONTRACT_UNCONFIRMED",reason)
        raise SystemExit(1)
