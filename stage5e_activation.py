"""One-time Stage 5E activation path: private metadata, no research release."""
import argparse
import json
import os
import re
from pathlib import Path
from stage5d_commissioning import PostgresLedger, _exchange, check_envelope, mock_fetch, Blocked
from stage5c_uk_mapping import validate, LEADS

APPROVAL="AUTHORIZE_TWO_KEEPA_LOOKUPS"
# Stage 4 and 5D latches remain false. This independent path is solely a
# manually approved one-time category check with a disarmed database by default.

class PrivateLedger(PostgresLedger):
    def claim(self): return self._call("SELECT stage5e.claim()")
    def can_dispatch(self,state): return self._call("SELECT stage5e.can_dispatch(%s)",(state,)) is True
    def root_ok(self,n): return self._call("SELECT stage5e.record_root(%s)",(n,)) is True
    def finish_with_evidence(self,n,payload):
        return self._call("SELECT stage5e.finish_with_evidence(%s,%s::jsonb)",(n,json.dumps(payload,separators=(",",":")))) is True
    def block(self): return self._call("SELECT stage5e.block()") is True
    def purge(self): return self._call("SELECT stage5e.purge_expired()")

def minimize(mapping):
    # allowlist exact metadata only: no raw response, product stats, key or URLs.
    matches=[]
    for row in mapping["structural_matches"]:
        cid=row["category_id"]
        matches.append({"category_id":cid,"family":LEADS[cid][0],
            "root_id":row["root_id"],"path":row["path"],"status":"STRUCTURAL_MATCH_REVIEW_REQUIRED"})
    withheld=[{"category_id":r["category_id"],"reason":r["reason"]} for r in mapping["withheld"]]
    return {"mode":"PRIVATE_CATEGORY_VERIFICATION","market":"UK","registry_approved":False,
            "matches":matches,"withheld":withheld,"validation_status":mapping["status"]}

def _run(ledger,fetch,*,simulated):
    attempts=0
    def status(code):
        return {"status":code,"simulated":simulated,"simulated_attempts":attempts if simulated else 0,
                "provider_attempts":0 if simulated else attempts,"registry_approved":False,
                "commercial_research_enabled":False,"purchases_enabled":False}
    try: deadline=ledger.claim()
    except Exception: return status("LEDGER_UNAVAILABLE")
    if deadline is None: return status("CLAIM_BLOCKED")
    try:
        if not ledger.can_dispatch("CLAIMED"): raise Blocked("ROOT_DISPATCH_BLOCKED")
        attempts+=1
        root=fetch("root",deadline,lambda:ledger.can_dispatch("CLAIMED"))
        first=check_envelope(root,"root")
        if not ledger.root_ok(first) or not ledger.can_dispatch("ROOT_OK"): raise Blocked("ROOT_SETTLEMENT_BLOCKED")
        attempts+=1
        batch=fetch("batch",deadline,lambda:ledger.can_dispatch("ROOT_OK"))
        second=check_envelope(batch,"batch")
        mapping=validate(root,batch)
        # Provenance of an offline fixture is never represented as live.
        payload=minimize(mapping)
        if simulated: payload["mode"]="PRIVATE_CATEGORY_VERIFICATION_SIMULATED"
        # Test database adapter deliberately rewrites simulated marker only in offline tests;
        # live database accepts private verification mode exclusively.
        if not ledger.finish_with_evidence(second,payload): raise Blocked("PRIVATE_SETTLEMENT_BLOCKED")
        return status("MOCK_PRIVATE_EVIDENCE_READY" if simulated else "PRIVATE_EVIDENCE_ACCOUNTED_REVIEW_REQUIRED")
    except Exception:
        try: ledger.block()
        except Exception: pass
        return status("UNCERTAIN_OR_BLOCKED_NO_RETRY")

def run_live(env=None):
    e=os.environ if env is None else env
    # All conditions must be true. Never pass legacy provider secrets.
    if (e.get("STAGE5E_CATEGORY_ENABLED")!="true" or e.get("STAGE5E_RETENTION_ENABLED")!="true"
        or e.get("STAGE5E_APPROVAL")!=APPROVAL):
        return {"status":"DISARMED","provider_attempts":0}
    key=e.get("STAGE5D_KEEPA_API_KEY"); dsn=e.get("STAGE5D_LEDGER_URL")
    if not key or not re.fullmatch(r"[A-Za-z0-9_-]{16,256}",key) or not dsn:
        return {"status":"CREDENTIALS_NOT_CONFIGURED","provider_attempts":0}
    from stage4_service import _connect
    ledger=PrivateLedger(lambda:_connect(dsn,"monitor_ingestion"))
    return _run(ledger,lambda k,d,c:_exchange(k,key,deadline=d,dispatch_check=c),simulated=False)

def purge(env=None):
    e=os.environ if env is None else env
    if e.get("STAGE5E_RETENTION_ENABLED")!="true": return "DISARMED"
    dsn=e.get("STAGE5D_LEDGER_URL")
    if not dsn: return "LEDGER_NOT_CONFIGURED"
    try:
        from stage4_service import _connect
        count=PrivateLedger(lambda:_connect(dsn,"monitor_ingestion")).purge()
        return "PRIVATE_RETENTION_CHECKED" if type(count) is int and count>=0 else "RETENTION_REVIEW_REQUIRED"
    except Exception: return "RETENTION_REVIEW_REQUIRED"

class MockLedger:
    def __init__(self):
        from stage5d_commissioning import MockLedger as Core
        self.core=Core(); self.evidence=None
    def claim(self): return self.core.claim()
    def can_dispatch(self,state): return self.core.can_dispatch(state)
    def root_ok(self,n): return self.core.root_ok(n)
    def finish_with_evidence(self,n,payload):
        if not self.core.finish(n): return False
        self.evidence=payload
        return True
    def block(self): return self.core.block()

def report():
    ledger=MockLedger()
    first=_run(ledger,mock_fetch(),simulated=True)
    replay=_run(ledger,mock_fetch(),simulated=True)
    return dict(stage="5E",status="OFFLINE_ACTIVATION_READY",first=first,replay=replay,
                sample_private_evidence=ledger.evidence,default_live=run_live({}),default_purge=purge({}),
                production_ready=False,provider_requests=0,paid_calls=0,production_database_writes=0)

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--mode",choices=("offline","live","purge"),default="offline")
    p.add_argument("--output",type=Path)
    a=p.parse_args()
    if a.mode=="offline":
        r=report()
        if a.output: a.output.write_text(json.dumps(r,indent=2,sort_keys=True)+"\n")
        print(r["status"]); return 0
    # Never publish live evidence, tokens, source data or exception strings in public logs.
    if a.mode=="live":
        code=run_live()["status"]
        print(code); return 0 if code=="PRIVATE_EVIDENCE_ACCOUNTED_REVIEW_REQUIRED" else 1
    code=purge()
    print(code); return 0 if code in ("PRIVATE_RETENTION_CHECKED","DISARMED") else 1

if __name__=="__main__": raise SystemExit(main())
