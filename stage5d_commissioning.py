"""One-time two-request commissioning rehearsal. Production release remains hard-disarmed."""
import argparse
import gzip
import http.client
import io
import json
import os
import re
import ssl
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlencode

from stage5c_uk_mapping import LEADS, ROOT_NAMES, parse, node_map, fixture, validate
LIVE_RELEASED = False
HOST = "api.keepa.com"
APPROVAL = "AUTHORIZE_TWO_KEEPA_LOOKUPS"
MAX_WIRE = 2_000_000
MAX_BODY = 2_000_000
TIMEOUT = 20

class Blocked(Exception):
    pass

def params(kind):
    if kind=="root":
        return {"domain":2,"category":"0","parents":0}
    if kind=="batch":
        return {"domain":2,"category":",".join(str(x) for x in LEADS),"parents":1}
    raise Blocked("INVALID_KIND")

def check_envelope(raw, kind):
    # Stage 5C parser rejects unexpected costs, duplicated keys and provider errors.
    doc=parse(raw)
    balance=doc.get("tokensLeft")
    if type(balance) is not int or balance<0:
        raise Blocked("BALANCE_UNKNOWN_OR_NEGATIVE")
    cats=node_map(doc.get("categories"))
    if kind=="root":
        if (not cats or any(n["parent"]!=0 for n in cats.values())
            or not any(n["name"] in ROOT_NAMES and n["isBrowseNode"] for n in cats.values())):
            raise Blocked("INVALID_ROOT_RESPONSE")
        if balance<1:
            raise Blocked("INSUFFICIENT_SECOND_REQUEST_BALANCE")
    elif kind=="batch":
        if set(cats)-set(LEADS):
            raise Blocked("UNEXPECTED_CATEGORY")
        node_map(doc.get("categoryParents"))
    else:
        raise Blocked("INVALID_KIND")
    return doc["tokensConsumed"]

def _exchange(kind, key, *, deadline, dispatch_check):
    """Fixed HTTPS endpoint, no redirects/retries, no logging of URL/body."""
    if not isinstance(key,str) or not re.fullmatch(r"[A-Za-z0-9_-]{16,256}",key):
        raise Blocked("INVALID_CREDENTIAL_FORMAT")
    query="/category?"+urlencode(dict(params(kind),key=key))
    connection=None
    started=time.monotonic()
    try:
        if datetime.now(timezone.utc)>=deadline: raise Blocked("EXPIRED")
        connection=http.client.HTTPSConnection(HOST,443,timeout=TIMEOUT,context=ssl.create_default_context())
        connection.connect()
        if (not dispatch_check() or datetime.now(timezone.utc)>=deadline
            or time.monotonic()-started>=TIMEOUT): raise Blocked("DISPATCH_BLOCKED")
        connection.request("GET",query,headers={"Accept":"application/json","Accept-Encoding":"gzip","Connection":"close"})
        response=connection.getresponse()
        if response.status!=200: raise Blocked("HTTP_UNCERTAIN")
        encoding=(response.getheader("Content-Encoding") or "").strip().lower()
        if encoding not in ("gzip","identity",""): raise Blocked("UNSUPPORTED_ENCODING")
        wire=bytearray()
        while True:
            if time.monotonic()-started>=TIMEOUT: raise Blocked("TIME_LIMIT")
            chunk=response.read1(min(65536,MAX_WIRE+1-len(wire)))
            if not chunk: break
            wire.extend(chunk)
            if len(wire)>MAX_WIRE: raise Blocked("WIRE_LIMIT")
        if encoding=="gzip":
            with gzip.GzipFile(fileobj=io.BytesIO(wire)) as gz: raw=gz.read(MAX_BODY+1)
        else: raw=bytes(wire)
        if len(raw)>MAX_BODY or time.monotonic()-started>=TIMEOUT or datetime.now(timezone.utc)>=deadline:
            raise Blocked("BODY_OR_TIME_LIMIT")
        return raw
    except Blocked:
        raise
    except Exception:
        raise Blocked("TRANSPORT_UNCERTAIN") from None
    finally:
        if connection:
            try: connection.close()
            except Exception: pass

class PostgresLedger:
    def __init__(self, connect): self.connect=connect
    def _call(self, sql, args=()):
        # Each operation commits independently; a reservation precedes every send.
        conn=self.connect()
        try:
            with conn,conn.cursor() as c:
                c.execute("SET LOCAL statement_timeout = '8s'")
                c.execute("SET LOCAL lock_timeout = '5s'")
                c.execute(sql,args)
                return c.fetchone()[0]
        finally:
            conn.close()
    def claim(self): return self._call("SELECT stage5d.claim()")
    def can_dispatch(self,state): return self._call("SELECT stage5d.can_dispatch(%s)",(state,)) is True
    def root_ok(self,actual): return self._call("SELECT stage5d.record_root(%s)",(actual,)) is True
    def finish(self,actual): return self._call("SELECT stage5d.finish(%s)",(actual,)) is True
    def block(self): return self._call("SELECT stage5d.block()") is True

def result(status, attempts=0, simulated=True, **extra):
    return dict(status=status, evidence_kind="SIMULATED" if simulated else "LIVE_ACCOUNTING_ONLY",
        simulated_attempts=attempts if simulated else 0,
        provider_attempts=0 if simulated else attempts,
        verified_provider_category_ids=[], approved_for_live_research=[],
        commercial_research_enabled=False,purchases_enabled=False,**extra)

def _run(ledger, fetch, *, simulated):
    attempts=0
    try:
        deadline=ledger.claim()
    except Exception:
        return result("LEDGER_UNAVAILABLE",simulated=simulated)
    if deadline is None:
        return result("CLAIM_BLOCKED",simulated=simulated)
    try:
        if not ledger.can_dispatch("CLAIMED"): raise Blocked("ROOT_DISPATCH_BLOCKED")
        attempts+=1
        root=fetch("root",deadline,lambda:ledger.can_dispatch("CLAIMED"))
        first=check_envelope(root,"root")
        if not ledger.root_ok(first): raise Blocked("ROOT_SETTLEMENT_BLOCKED")
        if not ledger.can_dispatch("ROOT_OK"): raise Blocked("BATCH_DISPATCH_BLOCKED")
        attempts+=1
        batch=fetch("batch",deadline,lambda:ledger.can_dispatch("ROOT_OK"))
        second=check_envelope(batch,"batch")
        mapping=validate(root,batch)
        # A structurally valid but unmatched response is not a successful registry.
        # Complete accounting; never persist response payloads, IDs or provider paths.
        if not ledger.finish(second): raise Blocked("FINAL_SETTLEMENT_BLOCKED")
        return result("MOCK_LOOKUPS_ACCOUNTED" if simulated else "LOOKUPS_ACCOUNTED_REVIEW_REQUIRED",
                      attempts,simulated,known_actual_tokens=first+second,
                      mapping_structure_pass=mapping["status"]=="OFFLINE_MAPPING_STRUCTURE_READY",
                      structural_match_count=len(mapping["structural_matches"]))
    except Exception:
        try: ledger.block()
        except Exception: pass
        # A failed settlement may leave CLAIMED/ROOT_OK. Both permanently block replay.
        return result("UNCERTAIN_OR_BLOCKED_NO_RETRY",attempts,simulated)

def run_live(env=None):
    if not LIVE_RELEASED: return result("LIVE_RELEASE_BLOCKED",simulated=False)
    env=os.environ if env is None else env
    if env.get("STAGE5D_LIVE_ENABLED")!="true" or env.get("STAGE5D_APPROVAL")!=APPROVAL:
        return result("NOT_AUTHORIZED",simulated=False)
    key=env.get("STAGE5D_KEEPA_API_KEY")
    dsn=env.get("STAGE5D_LEDGER_URL")
    if not key or not re.fullmatch(r"[A-Za-z0-9_-]{16,256}",key) or not dsn:
        return result("CREDENTIALS_NOT_CONFIGURED",simulated=False)
    # Compatible with the established restricted Neon ingestion role.
    from stage4_service import _connect
    ledger=PostgresLedger(lambda:_connect(dsn,"monitor_ingestion"))
    return _run(ledger,lambda k,d,c:_exchange(k,key,deadline=d,dispatch_check=c),simulated=False)

class MockLedger:
    """Not a live ledger; only used for deterministic offline evidence."""
    def __init__(self): self.state="ARMED"
    def claim(self):
        if self.state!="ARMED": return None
        self.state="CLAIMED"
        return datetime(2099,1,1,tzinfo=timezone.utc)
    def can_dispatch(self,state): return self.state==state
    def root_ok(self,actual):
        if self.state!="CLAIMED": return False
        self.state="ROOT_OK"; return True
    def finish(self,actual):
        if self.state!="ROOT_OK": return False
        self.state="COMPLETE"; return True
    def block(self): self.state="BLOCKED"; return True

def mock_fetch():
    r,b=fixture()
    r["tokensLeft"]=100; b["tokensLeft"]=99
    data={"root":json.dumps(r).encode(),"batch":json.dumps(b).encode()}
    return lambda k,d,c:data[k] if c() else (_ for _ in ()).throw(Blocked("DISARMED"))

def report():
    ledger=MockLedger()
    first=_run(ledger,mock_fetch(),simulated=True)
    replay=_run(ledger,mock_fetch(),simulated=True)
    blocked=run_live({})
    return dict(stage="5D",status="OFFLINE_COMMISSIONING_READY",
        mock_first=first,mock_replay=replay,live_gate=blocked,
        provider_requests=0,paid_calls=0,production_database_writes=0,
        verified_provider_category_ids=[],approved_for_live_research=[],
        live_released=LIVE_RELEASED,production_ready=False)

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--output",type=Path)
    parser.add_argument("--live",action="store_true")
    args=parser.parse_args()
    if args.live:
        r=run_live()
        print(r["status"])  # No provider-specific result, accounting or secrets in public logs.
        return 0 if r["status"]=="LOOKUPS_ACCOUNTED_REVIEW_REQUIRED" else 1
    r=report()
    if args.output: args.output.write_text(json.dumps(r,indent=2,sort_keys=True)+"\n")
    print(r["status"])
    return 0

if __name__=="__main__": raise SystemExit(main())
