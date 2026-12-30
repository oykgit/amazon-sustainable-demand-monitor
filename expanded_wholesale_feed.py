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
    # Read only one line, and never print body data. Recognize BOM-encoded text.
    if raw.startswith((b"\xff\xfe",b"\xfe\xff")):
        # Stop on the first aligned UTF-16 newline; never ignore malformed header bytes.
        newline=b"\n\x00" if raw.startswith(b"\xff\xfe") else b"\x00\n"
        stop=next((i for i in range(2,len(raw)-1,2) if raw[i:i+2]==newline),len(raw)//2*2)
        text=raw[:stop].decode("utf-16").rstrip("\r")
    else:
        text=raw.split(b"\n",1)[0].rstrip(b"\r").decode("utf-8-sig")
    if len(text)>10000:raise ValueError("HEADER_SIZE")
    if not text.strip() or text.lstrip().startswith("<"):raise ValueError("FEED_NON_TABLE")
    candidates=[]
    shape=[]
    for delimiter,label in (("\t","TSV"),(",","CSV"),(";","SEMICOLON"),("|","PIPE")):
        try:
            names=[x.strip() for x in next(csv.reader([text],delimiter=delimiter,strict=True))]
        except csv.Error:
            continue
        valid=[bool(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9 _()/%&.\-+#:'\[\]£€]{0,80}",x)) for x in names]
        bad=len(names)-sum(valid)
        duplicates=len(names)-len({x.casefold() for x in names})
        normalized={"".join(c for c in x.lower() if c.isalnum()) for x,ok in zip(names,valid) if ok}
        identity=any("barcode" in x or x in ("ean","ean13","gtin","gtin13","gtin14","upc") for x in normalized)
        price=any("price" in x or "cost" in x for x in normalized)
        shape.append((label,len(names),bad,duplicates,identity,price))
        stock=any("stock" in x or "quantity" in x for x in normalized)
        # One unrecognized, nonessential column may be ignored, never used for matching.
        if 5<=len(names)<=150 and bad<=1 and not duplicates and identity and price and stock:
            sanitized=[x if ok else f"__IGNORED_COLUMN_{i+1}__" for i,(x,ok) in enumerate(zip(names,valid))]
            candidates.append((sanitized,delimiter))
    if len(candidates)==1:return candidates[0]
    # Only counts and boolean field-presence signals; no column values.
    print("SUPPLIER_HEADER_SHAPE",shape)
    raise ValueError("FEED_HEADER_AMBIGUOUS" if candidates else "FEED_HEADER")

if __name__=="__main__":
    try:
        cols,delimiter=header(download(header_only=True))
        print("SUPPLIER_FEED_HEADER_VERIFIED")
        print("delimiter:", {"\t":"TSV",",":"CSV",";":"SEMICOLON","|":"PIPE"}[delimiter])
        print("columns:", " | ".join(cols))
    except Exception as exc:
        # Never print a network response, URL credentials, product data or stack trace.
        known={"FEED_REDIRECT_SCOPE","FEED_SCOPE","FEED_RESPONSE","FEED_SIZE","HEADER_SIZE","FEED_HEADER","UNRECOGNIZED_CATALOGUE_HEADER","FEED_NON_TABLE","FEED_HEADER_AMBIGUOUS"}
        reason=str(exc) if type(exc) is ValueError and str(exc) in known else type(exc).__name__
        print("SUPPLIER_FEED_CONTRACT_UNCONFIRMED",reason)
        raise SystemExit(1)
