"""One-time, separately authorized UK root diagnostic. Never does a category batch."""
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

from stage5c_uk_mapping import parse
from stage5d_commissioning import PostgresLedger, HOST, MAX_WIRE, TIMEOUT
from stage5f_diagnostics import (
    SyntheticResponse, diagnose, _decode, _fixture_bytes, HTTP_CODES, KNOWN_REASONS,
    TRANSPORT_FAILURES,
)

APPROVAL="AUTHORIZE_ONE_KEEPA_ROOT_DIAGNOSTIC"
REASONS=frozenset(HTTP_CODES.values()) | KNOWN_REASONS | TRANSPORT_FAILURES | frozenset({
    "HTTP_OTHER_NON_SUCCESS","INVALID_HTTP_STATUS","INVALID_SYNTHETIC_INPUT",
    "INVALID_REQUEST_KIND","WIRE_LIMIT_OR_INVALID_TYPE","DECOMPRESSED_BODY_LIMIT",
    "GZIP_DECODE_FAILURE","UNSUPPORTED_ENCODING","INVALID_JSON","INVALID_TEXT_ENCODING",
    "BLANK_CATEGORY_PLACEHOLDER_REVIEW","UNKNOWN_VALIDATION_FAILURE",
    "ENVELOPE_ACCEPTED","EXPIRED_BEFORE_SEND","LEDGER_GATE_UNCONFIRMED","TIME_LIMIT",
})

def summarize(response):
    """Fixed diagnostic and bounded reported token cost; never return a response body."""
    reason=diagnose(response,"root")
    if reason not in REASONS: reason="UNKNOWN_VALIDATION_FAILURE"
    cost=None
    if isinstance(response,SyntheticResponse) and response.transport_failure is None and response.status==200:
        raw,status=_decode(response)
        if status=="DECODED":
            try: cost=parse(raw)["tokensConsumed"]
            except Exception: pass
    return reason,cost

class RecoveryLedger(PostgresLedger):
    def claim(self): return self._call("SELECT stage5g.claim()")
    def authorize_send(self): return self._call("SELECT stage5g.authorize_send()") is True
    def finish(self,reason,actual): return self._call("SELECT stage5g.finish(%s,%s)",(reason,actual)) is True

def root_exchange(key, deadline, authorize_send, *, connection_factory=None):
    """Exactly one fixed GET after a committed dispatch gate; no redirects or retry."""
    conn=None
    phase="connect"
    started=time.monotonic()
    def failure(reason):
        return SyntheticResponse(transport_failure=reason), None
    try:
        if datetime.now(timezone.utc)>=deadline:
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
        conn.request("GET","/category?"+urlencode({"domain":2,"category":0,"parents":0,"key":key}),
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

def _execute(ledger, fetch):
    """No retry even if claim, send, or settlement outcome is uncertain."""
    try: deadline=ledger.claim()
    except Exception: return "LEDGER_CLAIM_UNCONFIRMED_NO_RETRY"
    if deadline is None: return "CLAIM_BLOCKED"
    try:
        response,explicit_reason=fetch(deadline,ledger.authorize_send)
        if explicit_reason is not None:
            reason=explicit_reason if explicit_reason in REASONS else "TRANSPORT_UNCERTAIN"
            cost=None
        else: reason,cost=summarize(response)
    except Exception:
        reason,cost="TRANSPORT_UNCERTAIN",None
    try:
        if not ledger.finish(reason,cost): return "SETTLEMENT_UNCONFIRMED_NO_RETRY"
    except Exception:
        return "SETTLEMENT_UNCONFIRMED_NO_RETRY"
    return "ROOT_DIAGNOSTIC_ACCOUNTED_REVIEW_REQUIRED" if reason=="ENVELOPE_ACCEPTED" else "BLOCKED_"+reason

def run_live(env=None):
    e=os.environ if env is None else env
    if (e.get("STAGE5G_ROOT_ENABLED")!="true" or e.get("STAGE5G_APPROVAL")!=APPROVAL
        or e.get("STAGE5E_CATEGORY_ENABLED")!="false" or e.get("STAGE5E_RETENTION_ENABLED")!="true"):
        return "DISARMED"
    key=e.get("STAGE5D_KEEPA_API_KEY"); dsn=e.get("STAGE5D_LEDGER_URL")
    if not key or not re.fullmatch(r"[A-Za-z0-9_-]{16,256}",key) or not dsn:
        return "CREDENTIALS_NOT_CONFIGURED"
    from stage4_service import _connect
    ledger=RecoveryLedger(lambda:_connect(dsn,"monitor_ingestion"))
    return _execute(ledger,lambda deadline,gate:root_exchange(key,deadline,gate))

class MockLedger:
    def __init__(self):
        self.state="ARMED";self.reason=None;self.actual=None;self.dispatches=0
    def claim(self):
        if self.state!="ARMED": return None
        self.state="CLAIMED"
        return datetime(2099,1,1,tzinfo=timezone.utc)
    def authorize_send(self):
        if self.state!="CLAIMED": return False
        self.state="DISPATCHED"; self.dispatches+=1;return True
    def finish(self,reason,actual):
        if self.state not in ("CLAIMED","DISPATCHED"): return False
        if reason=="ENVELOPE_ACCEPTED" and (self.state!="DISPATCHED" or actual not in (0,1)): return False
        if self.state=="CLAIMED" and actual is not None: return False
        self.state="COMPLETE" if reason=="ENVELOPE_ACCEPTED" else "BLOCKED"
        self.reason=reason;self.actual=actual;return True

def simulate(response):
    ledger=MockLedger()
    def fake(deadline,gate):
        return (response,None) if gate() else (None,"DISPATCH_BLOCKED")
    first=_execute(ledger,fake); replay=_execute(ledger,fake)
    return dict(status=first,replay=replay,dispatches=ledger.dispatches,state=ledger.state,
                reason=ledger.reason,reported_cost=ledger.actual)

def report():
    root,_=_fixture_bytes()
    cases={"root_ok":simulate(SyntheticResponse(body=root)),
           "access_error":simulate(SyntheticResponse(status=402)),
           "malformed":simulate(SyntheticResponse(body=b'bad')),
           "rate_limit":simulate(SyntheticResponse(status=429))}
    assert all(v["dispatches"]==1 and v["replay"]=="CLAIM_BLOCKED" for v in cases.values())
    assert cases["root_ok"]["state"]=="COMPLETE"
    assert all(v["state"]=="BLOCKED" for k,v in cases.items() if k!="root_ok")
    return dict(stage="5G",status="OFFLINE_ROOT_RECOVERY_READY_NOT_AUTHORIZED",
                evidence_kind="SYNTHETIC_ONLY",cases=cases,default_live=run_live({}),
                prior_attempt_reset=False,provider_requests=0,paid_calls=0,
                production_database_writes=0,production_ready=False,
                category_registration_enabled=False,commercial_research_enabled=False,
                purchases_enabled=False,planned_max_tokens=1)

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode",choices=("offline","live"),default="offline")
    parser.add_argument("--output",type=Path)
    a=parser.parse_args()
    if a.mode=="live":
        try: code=run_live()
        except Exception: code="LIVE_CONFIGURATION_OR_RUNTIME_UNCONFIRMED_NO_RETRY"
        print(code)
        return 0 if code=="ROOT_DIAGNOSTIC_ACCOUNTED_REVIEW_REQUIRED" else 1
    r=report()
    if a.output: a.output.write_text(json.dumps(r,indent=2,sort_keys=True)+"\n")
    print(r["status"]); return 0

if __name__=="__main__": raise SystemExit(main())
