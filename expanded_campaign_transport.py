"""Candidate fixed-host Keepa transport. Never invoked by hard-disarmed CLI."""
import http.client
import re
import ssl
import time
from datetime import datetime,timezone
from urllib.parse import urlencode
import broad_discovery_plan as plan
from stage5o_product_discovery import batch_plan,decode,MAX_WIRE
from stage5d_commissioning import HOST

def valid_plan(request,day):
    if any(request==(r["endpoint"],r["params"]) for r in plan.search_plan(day)):
        return True
    try:
        return request==batch_plan(request[1]["asin"].split(","))
    except (ValueError,TypeError,KeyError,IndexError,AttributeError):
        return False

def exchange(request,key,deadline,gate,day):
    conn=None
    started=time.monotonic()
    try:
        if (not valid_plan(request,day) or not re.fullmatch(r"[A-Za-z0-9_-]{16,256}",key)
                or datetime.now(timezone.utc)>=deadline):return None
        conn=http.client.HTTPSConnection(HOST,443,timeout=45,context=ssl.create_default_context())
        conn.connect()
        if not gate() or datetime.now(timezone.utc)>=deadline:return None
        conn.request("GET",request[0]+"?"+urlencode({**request[1],"key":key}),
                     headers={"Accept":"application/json","Accept-Encoding":"gzip","Connection":"close"})
        r=conn.getresponse()
        if r.status!=200:return None
        body=bytearray()
        while True:
            if time.monotonic()-started>=60 or datetime.now(timezone.utc)>=deadline:return None
            b=r.read1(min(65536,MAX_WIRE+1-len(body)))
            if not b:break
            body.extend(b)
            if len(body)>MAX_WIRE:return None
        if datetime.now(timezone.utc)>=deadline or time.monotonic()-started>=60:return None
        return decode(bytes(body),(r.getheader("Content-Encoding") or "").lower().strip())
    except Exception:return None
    finally:
        if conn:
            try:conn.close()
            except Exception:pass
