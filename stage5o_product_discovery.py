"""One-shot UK product-first pilot. No orders, exports, or automatic retries."""
import argparse
import bisect
import http.client
import json
import os
import re
import ssl
import time
import zlib
from datetime import datetime, timezone
from statistics import median
from urllib.parse import urlencode

from stage5d_commissioning import PostgresLedger, HOST

APPROVAL = "AUTHORIZE_ONE_STAGE5O_UP_TO_FOUR_REQUESTS_36_TOKENS"
SUCCESS = "PRIVATE_PRODUCT_SCREEN_EVIDENCE_READY_REVIEW_REQUIRED"
PURGED = "STAGE5O_RETENTION_CHECKED"
TERMS = {"cleaning_brush":"manual household cleaning brush", "drawer_organiser":"drawer organiser", "storage_basket":"household storage basket"}
REQUIRED = {"STAGE5O_DISCOVERY_ENABLED":"true","STAGE5O_RETENTION_ENABLED":"true","STAGE5O_APPROVAL":APPROVAL,
            **{f"STAGE5{x}_DISCOVERY_ENABLED":"false" for x in ("K","L","N")},
            **{f"STAGE5{x}_RETENTION_ENABLED":"true" for x in ("E","K","L","N")},
            "STAGE5I_BATCH_ENABLED":"false","STAGE5G_ROOT_ENABLED":"false","STAGE5E_CATEGORY_ENABLED":"false"}
ASIN = re.compile(r"[A-Z0-9]{10}")
RISK = re.compile(r"\b(food|kitchen|dish|dishes|drink|baby|infant|child(?:ren)?|kids?|toy|pet|animal|medical|medicine|cosmetic|skin|hair|teeth|tooth|oral|chemical|pesticide|battery|batteries|electric|electrical|powered|flammable|supplement|edible|ingestible|bamboo|cutlery|cooking|cookware|bath(?:ing)?|personal care|health|beauty|laundry detergent|weapon|knife|knives)\b",re.I)
FAMILY = {"cleaning_brush":r"\b(?:cleaning|scrub(?:bing)?)\b.*\bbrush(?:es)?\b|\bbrush(?:es)?\b.*\b(?:cleaning|scrub(?:bing)?)\b",
          "drawer_organiser":r"\bdrawer\b.*\b(?:organi[sz]er|divider)s?\b",
          "storage_basket":r"\bstorage\b.*\bbaskets?\b"}
EPOCH = 1293840000
MAX_WIRE = 8*1024*1024
MAX_BODY = 24*1024*1024

def search_plan(family):
    return "/search", {"domain":2,"type":"product","term":TERMS[family],"asins-only":1}

def batch_plan(ids):
    if not isinstance(ids,list) or not 1<=len(ids)<=6 or len(set(ids))!=len(ids) or not all(isinstance(a,str) and ASIN.fullmatch(a) for a in ids):
        raise ValueError("invalid batch")
    return "/product", {"domain":2,"asin":",".join(ids),"history":1,"days":400,"stats":365,"update":48}

def valid_plan(plan):
    if any(plan==search_plan(f) for f in TERMS): return True
    try: return plan==batch_plan(plan[1]["asin"].split(","))
    except (ValueError,TypeError,KeyError,IndexError,AttributeError): return False

def unique(pairs):
    out={}
    for k,v in pairs:
        if k in out: raise ValueError("duplicate key")
        out[k]=v
    return out

def nonfinite(_): raise ValueError("nonfinite")
def decode(raw,encoding):
    if len(raw)>MAX_WIRE: raise ValueError("wire limit")
    if encoding=="gzip":
        z=zlib.decompressobj(16+zlib.MAX_WBITS)
        raw=z.decompress(raw,MAX_BODY+1)
        if len(raw)>MAX_BODY or not z.eof or z.unused_data or z.unconsumed_tail: raise ValueError("gzip limit")
    elif encoding not in ("","identity"): raise ValueError("encoding")
    obj=json.loads(raw.decode("utf-8"),object_pairs_hook=unique,parse_constant=nonfinite)
    if not isinstance(obj,dict): raise ValueError("envelope")
    return obj

def exchange(plan,key,deadline,gate):
    conn=None
    started=time.monotonic()
    try:
        if not valid_plan(plan) or datetime.now(timezone.utc)>=deadline: return None
        conn=http.client.HTTPSConnection(HOST,443,timeout=45,context=ssl.create_default_context())
        conn.connect()
        if not gate() or datetime.now(timezone.utc)>=deadline: return None
        conn.request("GET",plan[0]+"?"+urlencode({**plan[1],"key":key}),headers={"Accept":"application/json","Accept-Encoding":"gzip","Connection":"close"})
        r=conn.getresponse()
        if r.status!=200: return None
        body=bytearray()
        while True:
            if time.monotonic()-started>=60 or datetime.now(timezone.utc)>=deadline: return None
            b=r.read1(min(65536,MAX_WIRE+1-len(body)))
            if not b: break
            body.extend(b)
            if len(body)>MAX_WIRE: return None
        if datetime.now(timezone.utc)>=deadline or time.monotonic()-started>=60: return None
        return decode(bytes(body),(r.getheader("Content-Encoding") or "").lower().strip())
    except Exception: return None
    finally:
        if conn:
            try: conn.close()
            except Exception: pass

def integer(x,lo=0,hi=2147483647): return type(x) is int and lo<=x<=hi

def pairs(raw,now):
    if not isinstance(raw,list) or not raw or len(raw)%2 or len(raw)>200000: raise ValueError("history")
    points=[]
    for t,v in zip(raw[::2],raw[1::2]):
        if not integer(t,0,now+5) or not integer(v,-2147483648,9223372036854775807) or (points and t<=points[-1][0]): raise ValueError("history")
        points.append((t,v))
    return points

def series(points,times):
    key=[p[0] for p in points]
    return [points[i][1] if (i:=bisect.bisect_right(key,t)-1)>=0 else None for t in times]

def screen(p,family,now):
    # Hold results have no identifier or provider-derived values.
    def hold(code): return {"family":family,"result_code":code,"asin":None,"months":None,"signal_months":None,"price_pence":None,"offer_count":None,"cost_ceiling_pence":None}
    if not isinstance(p,dict): return hold("MISSING_PRODUCT")
    title=p.get("title"); tree=p.get("categoryTree"); features=p.get("features") or []
    if (not isinstance(title,str) or not isinstance(tree,list) or not tree or not isinstance(features,list)
        or not all(isinstance(v,str) for v in features) or not all(isinstance(x,dict) and isinstance(x.get("name"),str) for x in tree)
        or type(p.get("productType")) is not int or p["productType"]!=0 or p.get("isAdultProduct") is not False
        or p.get("isRedirectASIN") is True or p.get("parentAsin") or p.get("ingredients") or p.get("isHeatSensitive") is True):
        return hold("IDENTITY_OR_SAFETY_HOLD")
    combined=" ".join([title,*features,*[x["name"] for x in tree if x["name"].strip().lower() not in ("home & kitchen","home and kitchen")]])
    if RISK.search(combined) or not re.search(FAMILY[family],title,re.I): return hold("IDENTITY_OR_SAFETY_HOLD")
    try:
        start=now-365*1440
        if not integer(p.get("trackingSince"),0,start) or not integer(p.get("lastUpdate"),now-3*1440,now+5): raise ValueError()
        hist=p["csv"]
        price=pairs(hist[1],now);offers=pairs(hist[11],now)
        refid=p.get("salesRankReference")
        if not integer(refid,1,9223372036854775807): raise ValueError()
        # A category-keyed series is independently comparable even when
        # the product's main rank changed. Never splice rank categories.
        category_series=p.get("salesRanks")
        if isinstance(category_series,dict) and str(refid) in category_series:
            rank=pairs(category_series[str(refid)],now)
        else:
            rank=pairs(hist[3],now)
            ref=pairs(p["salesRankReferenceHistory"],now)
            refs=series(ref,[start,now]+[t for t,v in ref if start<t<=now])
            if not refs or not integer(refs[0],1,9223372036854775807) or len(set(refs))!=1 or refs[0]!=refid: raise ValueError()
        times=[start+720+i*1440 for i in range(365)]
        ranks=series(rank,times);prices=series(price,times)
        months=signal=0; medprices=[]
        # 12 equal-length blocks over the trailing 365 days. Rank improvements are proxies.
        for m in range(12):
            a=m*365//12;b=(m+1)*365//12
            rr=ranks[a:b];pp=prices[a:b]
            if sum(integer(v,1) for v in rr)*10<9*len(rr) or sum(integer(v,1) for v in pp)*10<9*len(pp): continue
            months+=1;medprices.append(int(median([v for v in pp if integer(v,1)])))
            lo=start+a*1440;hi=start+b*1440
            if any(lo<=t<hi and integer(v,1) and integer(prev,1) and v<prev for (_,prev),(t,v) in zip(rank,rank[1:])): signal+=1
        if months!=12 or signal<10: return hold("DEMAND_PROXY_HOLD")
        selling=sorted(medprices)[2]
        count=series(offers,[now])[0]
        if not integer(selling,500,3000) or not integer(count,1,1000): return hold("PRICE_OR_COMPETITION_HOLD")
        # Illustrative all-in selling expense 40% of selling price + £1, target contribution 20%.
        # Not a real fee quote or verified profit.
        ceiling=max(0,(selling*40)//100-100)
        return {"family":family,"result_code":"PRELIMINARY_DEMAND_REVIEW","asin":p["asin"],"months":months,
                "signal_months":signal,"price_pence":selling,"offer_count":count,"cost_ceiling_pence":ceiling}
    except (ValueError,TypeError,KeyError,IndexError,OverflowError): return hold("HISTORY_OR_REFERENCE_HOLD")

class Ledger(PostgresLedger):
    def claim(self): return self._call("SELECT stage5o.claim()")
    def authorize_send(self,step,cost): return self._call("SELECT stage5o.authorize_send(%s,%s)",(step,cost)) is True
    def settle(self,step,actual,accepted,reason): return self._call("SELECT stage5o.settle(%s,%s,%s,%s)",(step,actual,accepted,reason)) is True
    def block(self,reason): return self._call("SELECT stage5o.block(%s)",(reason,)) is True
    def finish(self,rows): return self._call("SELECT stage5o.finish(%s::jsonb)",(json.dumps(rows,separators=(",",":")),)) is True
    def purge(self): return self._call("SELECT stage5o.purge_expired()")

def execute(ledger,fetch,now=None):
    try: deadline=ledger.claim()
    except Exception: return "CLAIM_UNCONFIRMED_NO_RETRY"
    if deadline is None: return "CLAIM_BLOCKED"
    step=0;balance=None;chosen={}; rows=[]
    def abort():
        try: ledger.block("SESSION_BLOCKED")
        except Exception: pass
        return "PRODUCT_DISCOVERY_BLOCKED_OR_UNCERTAIN_NO_RETRY"
    def call(plan,cost,validator):
        nonlocal step,balance
        if not valid_plan(plan) or step>=4 or (balance is not None and balance<cost): return None
        step+=1
        gated=False
        def gate():
            nonlocal gated
            if gated: return False
            gated=ledger.authorize_send(step,cost)
            return gated
        data=fetch(plan,deadline,gate)
        if not gated: return None
        actual=data.get("tokensConsumed") if isinstance(data,dict) else None
        actual=actual if integer(actual) else None
        ok=(isinstance(data,dict) and actual==cost and integer(data.get("tokensLeft")) and not data.get("error") and validator(data))
        if not ledger.settle(step,actual,ok,"ENVELOPE_ACCEPTED" if ok else "RESPONSE_REJECTED") or not ok: return None
        balance=data["tokensLeft"]
        return data
    try:
        for family in TERMS:
            def check(d):
                a=d.get("asinList")
                return isinstance(a,list) and len(a)<=20 and all(isinstance(v,str) and ASIN.fullmatch(v) for v in a) and len(set(a))==len(a)
            d=call(search_plan(family),10,check)
            if d is None: return abort()
            selected=[a for a in d["asinList"] if a not in chosen][:2]
            chosen.update({a:family for a in selected})
        if chosen:
            def check(d):
                p=d.get("products")
                return isinstance(p,list) and all(isinstance(v,dict) and isinstance(v.get("asin"),str) and v["asin"] in chosen and type(v.get("domainId")) is int and v["domainId"]==2 for v in p) and len({v["asin"] for v in p})==len(p)
            d=call(batch_plan(list(chosen)),len(chosen),check)
            if d is None: return abort()
            products={p["asin"]:p for p in d["products"]}
            minute=now if now is not None else int((time.time()-EPOCH)//60)
            rows=[screen(products.get(a),f,minute) for a,f in chosen.items()]
        if not ledger.finish(rows): return abort()
        return SUCCESS
    except Exception: return abort()

def run_live(env=None):
    e=os.environ if env is None else env
    if any(e.get(k)!=v for k,v in REQUIRED.items()): return "DISARMED"
    key=e.get("STAGE5D_KEEPA_API_KEY");dsn=e.get("STAGE5D_LEDGER_URL")
    if not key or not re.fullmatch(r"[A-Za-z0-9_-]{16,256}",key) or not dsn: return "CREDENTIALS_NOT_CONFIGURED"
    from stage4_service import _connect
    return execute(Ledger(lambda:_connect(dsn,"monitor_ingestion")),lambda p,d,g:exchange(p,key,d,g))

def purge(env=None):
    e=os.environ if env is None else env
    if e.get("STAGE5O_RETENTION_ENABLED")!="true": return "DISARMED"
    try:
        from stage4_service import _connect
        count=Ledger(lambda:_connect(e["STAGE5D_LEDGER_URL"],"monitor_ingestion")).purge()
        return PURGED if integer(count) else "RETENTION_REVIEW_REQUIRED"
    except Exception: return "RETENTION_REVIEW_REQUIRED"

if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--mode",choices=("live","purge"),required=True)
    arg=parser.parse_args()
    status=run_live() if arg.mode=="live" else purge()
    print(status)
    raise SystemExit(0 if status in (SUCCESS,PURGED) else 1)
