"""Bounded one-time discovery session; disabled unless separately authorized."""
import argparse
import http.client
import json
import os
import re
import socket
import ssl
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlencode

from stage5c_uk_mapping import parse, strict_id
from stage5d_commissioning import PostgresLedger, HOST, MAX_WIRE, TIMEOUT
from stage5f_diagnostics import SyntheticResponse, _decode, TRANSPORT_FAILURES
from stage5j_category_discovery import (
    RULES, search_plan, lookup_plan, envelope, _assess_in_memory, fixtures, response,
)

APPROVAL="AUTHORIZE_UP_TO_SIX_KEEPA_DISCOVERY_REQUESTS"
MAX_REQUESTS=6
SUCCESS="PRIVATE_DISCOVERY_EVIDENCE_READY_REVIEW_REQUIRED"

def valid_plan(plan):
    if not isinstance(plan,dict): return False
    if plan in search_plan(): return True
    if set(plan)!={"endpoint","params"} or plan["endpoint"]!="/category": return False
    p=plan["params"]
    if not isinstance(p,dict) or set(p)!={"domain","category","parents"}: return False
    if type(p["domain"]) is not int or p["domain"]!=2 or type(p["parents"]) is not int or p["parents"]!=1: return False
    ids=p["category"]
    if type(ids) is not str or not re.fullmatch(r"[1-9][0-9]*(?:,[1-9][0-9]*){0,9}",ids) or len(ids)>200: return False
    values=[int(v) for v in ids.split(",")]
    return len(set(values))==len(values) and all(strict_id(v) for v in values)

class DiscoveryLedger(PostgresLedger):
    def claim(self): return self._call("SELECT stage5k.claim()")
    def authorize_send(self,step): return self._call("SELECT stage5k.authorize_send(%s)",(step,)) is True
    def settle(self,step,actual,accepted,reason): return self._call("SELECT stage5k.settle(%s,%s,%s,%s)",(step,actual,accepted,reason)) is True
    def block(self,reason="SESSION_BLOCKED"): return self._call("SELECT stage5k.block(%s)",(reason,)) is True
    def finish(self,rows): return self._call("SELECT stage5k.finish(%s::jsonb)",(json.dumps(rows,separators=(",",":")),)) is True
    def purge(self): return self._call("SELECT stage5k.purge_expired()")

def exchange(plan,key, deadline, authorize_send, *, connection_factory=None):
    """Exactly one fixed GET after a committed dispatch gate; no redirects or retry."""
    conn=None
    phase="connect"
    started=time.monotonic()
    def failure(reason):
        return SyntheticResponse(transport_failure=reason), None
    try:
        if not valid_plan(plan) or datetime.now(timezone.utc)>=deadline:
            return failure("DISPATCH_BLOCKED")
        factory=connection_factory or http.client.HTTPSConnection
        conn=factory(HOST,443,timeout=TIMEOUT,context=ssl.create_default_context())
        conn.connect()
        if datetime.now(timezone.utc)>=deadline or time.monotonic()-started>=TIMEOUT:
            return failure("DISPATCH_BLOCKED")
        phase="gate"
        try:
            if not authorize_send(): return failure("DISPATCH_BLOCKED")
        except Exception:
            return None,"LEDGER_GATE_UNCONFIRMED"
        # A committed permit is consumed even if no bytes leave or the process crashes.
        phase="send"
        if datetime.now(timezone.utc)>=deadline or time.monotonic()-started>=TIMEOUT:
            return None,"EXPIRED_BEFORE_SEND"
        conn.request("GET",plan["endpoint"]+"?"+urlencode({**plan["params"],"key":key}),
                     headers={"Accept":"application/json","Accept-Encoding":"gzip","Connection":"close"})
        phase="read"
        resp=conn.getresponse()
        if resp.status!=200:
            return SyntheticResponse(status=resp.status),None
        encoding=(resp.getheader("Content-Encoding") or "").strip().lower()
        if encoding not in ("gzip","identity",""):
            return SyntheticResponse(encoding=encoding),None
        wire=bytearray()
        while True:
            if time.monotonic()-started>=TIMEOUT or datetime.now(timezone.utc)>=deadline:
                return None,"TIME_LIMIT"
            part=resp.read1(min(65536,MAX_WIRE+1-len(wire)))
            if not part: break
            wire.extend(part)
            if len(wire)>MAX_WIRE: return SyntheticResponse(body=bytes(wire)),None
        if time.monotonic()-started>=TIMEOUT or datetime.now(timezone.utc)>=deadline:
            return None,"TIME_LIMIT"
        return SyntheticResponse(status=200,encoding=encoding,body=bytes(wire)),None
    except ssl.SSLError: return failure("TLS_FAILURE")
    except socket.gaierror: return failure("DNS_FAILURE")
    except TimeoutError: return failure("CONNECT_TIMEOUT" if phase=="connect" else "READ_TIMEOUT")
    except ConnectionResetError: return failure("CONNECTION_RESET")
    except Exception: return failure("TRANSPORT_UNCERTAIN")
    finally:
        if conn:
            try: conn.close()
            except Exception: pass


def known_cost(r):
    if not isinstance(r,SyntheticResponse) or type(r.status) is not int or r.status!=200 or r.transport_failure is not None: return None
    raw,_=_decode(r)
    if raw is None: return None
    try: return parse(raw)["tokensConsumed"]
    except Exception: return None

def _execute(ledger, fetch):
    """Fixed five searches + optional single dynamic batch. No replay or automatic retry."""
    try: deadline=ledger.claim()
    except Exception: return "CLAIM_UNCONFIRMED_NO_RETRY"
    if deadline is None: return "CLAIM_BLOCKED"
    search={};lookup=None;step=0;balance=None; end_reason="SESSION_BLOCKED"
    def abort():
        try: ledger.block(end_reason)
        except Exception: pass
        return "DISCOVERY_BLOCKED_OR_UNCERTAIN_NO_RETRY"
    def call(plan):
        nonlocal step,balance,end_reason
        if not valid_plan(plan) or step>=MAX_REQUESTS:
            end_reason="REQUEST_CONTRACT_BLOCKED";return None
        if balance is not None and balance<1:
            end_reason="BALANCE_EXHAUSTED";return None
        step+=1
        r,explicit=fetch(plan,deadline,lambda:ledger.authorize_send(step))
        if explicit is not None:
            end_reason="DISPATCH_UNCERTAIN";return None
        data,reason=envelope(r)
        if isinstance(r,SyntheticResponse) and r.transport_failure in TRANSPORT_FAILURES:
            reason=r.transport_failure
        actual=known_cost(r)
        # A non-200, malformed, or unaccounted response consumes the dispatch
        # permit. No further requests after uncertain provider state.
        if data is None or actual is None:
            end_reason="RESPONSE_REJECTED"
            if not ledger.settle(step,actual,False,reason):
                end_reason="SETTLEMENT_UNCONFIRMED"
            return None
        if not ledger.settle(step,actual,True,"ENVELOPE_ACCEPTED"):
            end_reason="SETTLEMENT_UNCONFIRMED";return None
        balance=data[0]["tokensLeft"]
        return r
    try:
        for plan in search_plan():
            r=call(plan)
            if r is None: return abort()
            search[plan["family"]]=r
        plan=lookup_plan(search)
        if plan is not None:
            lookup=call(plan)
            if lookup is None: return abort()
        summary,selected=_assess_in_memory(search,lookup)
        if summary["lookup_status"] not in ("NO_LOOKUP_REQUIRED","LOOKUP_ENVELOPE_ACCEPTED"):
            end_reason="LOOKUP_RESPONSE_HELD";return abort()
        rows=[]
        for family in RULES:
            c=selected.get(family)
            rows.append({"family":family,"result_code":summary["families"][family],
                         "category_id":c.ident if c else None,"parent_id":c.parent if c else None})
        if not ledger.finish(rows):
            end_reason="EVIDENCE_SETTLEMENT_UNCONFIRMED";return abort()
        return SUCCESS
    except Exception: return abort()

def run_live(env=None):
    e=os.environ if env is None else env
    required={"STAGE5K_DISCOVERY_ENABLED":"true","STAGE5K_RETENTION_ENABLED":"true","STAGE5K_APPROVAL":APPROVAL,
              "STAGE5I_BATCH_ENABLED":"false","STAGE5G_ROOT_ENABLED":"false","STAGE5E_CATEGORY_ENABLED":"false","STAGE5E_RETENTION_ENABLED":"true"}
    if any(e.get(k)!=v for k,v in required.items()): return "DISARMED"
    key=e.get("STAGE5D_KEEPA_API_KEY");dsn=e.get("STAGE5D_LEDGER_URL")
    if not key or not re.fullmatch(r"[A-Za-z0-9_-]{16,256}",key) or not dsn: return "CREDENTIALS_NOT_CONFIGURED"
    from stage4_service import _connect
    ledger=DiscoveryLedger(lambda:_connect(dsn,"monitor_ingestion"))
    return _execute(ledger,lambda p,d,g:exchange(p,key,d,g))

def purge(env=None):
    e=os.environ if env is None else env
    if e.get("STAGE5K_RETENTION_ENABLED")!="true": return "DISARMED"
    dsn=e.get("STAGE5D_LEDGER_URL")
    if not dsn: return "LEDGER_NOT_CONFIGURED"
    try:
        from stage4_service import _connect
        n=DiscoveryLedger(lambda:_connect(dsn,"monitor_ingestion")).purge()
        return "NATIVE_DISCOVERY_RETENTION_CHECKED" if type(n) is int and n>=0 else "RETENTION_REVIEW_REQUIRED"
    except Exception: return "RETENTION_REVIEW_REQUIRED"

class MockLedger:
    def __init__(self):
        self.state="ARMED";self.dispatched=0;self.settled=0;self.costs=[];self.rows=None
    def claim(self):
        if self.state!="ARMED": return None
        self.state="CLAIMED"
        return datetime(2099,1,1,tzinfo=timezone.utc)
    def authorize_send(self,step):
        if self.state!="CLAIMED" or step!=self.settled+1 or self.dispatched!=self.settled or not 1<=step<=6: return False
        self.dispatched=step
        return True
    def settle(self,step,actual,accepted,reason):
        if self.state!="CLAIMED" or step!=self.dispatched or step!=self.settled+1 or (accepted and actual not in (0,1)): return False
        self.costs.append(actual);self.settled=step
        if not accepted:self.state="BLOCKED"
        return True
    def block(self,reason="SESSION_BLOCKED"):
        if self.state=="CLAIMED":self.state="BLOCKED";return True
        return False
    def finish(self,rows):
        if self.state!="CLAIMED" or self.settled!=self.dispatched or self.settled not in (5,6) or (self.settled==5 and any(r["category_id"] is not None for r in rows)):return False
        self.state="COMPLETE";self.rows=rows;return True

def rehearsal(searches,lookup):
    ledger=MockLedger()
    def fake(plan,deadline,gate):
        if not gate():return None,"DISPATCH_BLOCKED"
        return (searches[plan["family"]] if plan["endpoint"]=="/search" else lookup),None
    first=_execute(ledger,fake);replay=_execute(ledger,fake)
    return dict(status=first,replay=replay,dispatched=ledger.dispatched,settled=ledger.settled,state=ledger.state,
                private_rows_in_memory=0 if ledger.rows is None else len(ledger.rows),
                provisional_matches=0 if ledger.rows is None else sum(r["category_id"] is not None for r in ledger.rows))

def report():
    s,b=fixtures();searches={f:response(v) for f,v in s.items()}
    failed=dict(searches);failed[list(RULES)[1]]=SyntheticResponse(status=429)
    empty={f:response({"tokensConsumed":1,"tokensLeft":100,"categories":{}}) for f in RULES}
    partial=json.loads(json.dumps(b));partial["categories"].pop("999101")
    cases={"complete":rehearsal(searches,response(b)),"partial":rehearsal(searches,response(partial)),
           "no_matches":rehearsal(empty,None),"rate_limit":rehearsal(failed,response(b))}
    assert cases["complete"]["provisional_matches"]==5 and cases["complete"]["dispatched"]==6
    assert cases["partial"]["provisional_matches"]==4 and cases["no_matches"]["dispatched"]==5
    assert cases["rate_limit"]["dispatched"]==2
    assert all(v["replay"]=="CLAIM_BLOCKED" for v in cases.values())
    return dict(stage="5K",status="OFFLINE_LIVE_DISCOVERY_READY_NOT_AUTHORIZED",evidence_kind="SYNTHETIC_ONLY",
                cases=cases,default_live=run_live({}),default_purge=purge({}),provider_requests=0,paid_calls=0,
                production_database_writes=0,planned_max_tokens=6,prior_attempt_reset=False,
                category_registration_enabled=False,commercial_research_enabled=False,purchases_enabled=False,production_ready=False)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--mode",choices=("offline","live","purge"),default="offline");p.add_argument("--output",type=Path)
    a=p.parse_args()
    if a.mode=="offline":
        r=report()
        if a.output:a.output.write_text(json.dumps(r,indent=2,sort_keys=True)+"\n")
        print(r["status"]);return 0
    try: code=run_live() if a.mode=="live" else purge()
    except Exception: code="RUNTIME_UNCONFIRMED_NO_RETRY"
    print(code)
    return 0 if code in (SUCCESS,"NATIVE_DISCOVERY_RETENTION_CHECKED") else 1

if __name__=="__main__": raise SystemExit(main())
