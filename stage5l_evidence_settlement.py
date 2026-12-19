"""Stage 5L: one explicitly authorized recovery session; no replay of Stage 5K."""
import argparse
import json
import os
import re
from pathlib import Path

import stage5k_live_discovery as k
from stage5d_commissioning import PostgresLedger

APPROVAL="AUTHORIZE_ONE_STAGE5L_UP_TO_SIX_KEEPA_REQUESTS"
SUCCESS="PRIVATE_SETTLEMENT_RECOVERY_EVIDENCE_READY_REVIEW_REQUIRED"
PURGED="STAGE5L_RETENTION_CHECKED"
REQUIRED={"STAGE5L_DISCOVERY_ENABLED":"true","STAGE5L_RETENTION_ENABLED":"true",
          "STAGE5L_APPROVAL":APPROVAL,"STAGE5K_DISCOVERY_ENABLED":"false",
          "STAGE5K_RETENTION_ENABLED":"true","STAGE5I_BATCH_ENABLED":"false",
          "STAGE5G_ROOT_ENABLED":"false","STAGE5E_CATEGORY_ENABLED":"false",
          "STAGE5E_RETENTION_ENABLED":"true"}

class RecoveryLedger(PostgresLedger):
    def claim(self): return self._call("SELECT stage5l.claim()")
    def authorize_send(self,step): return self._call("SELECT stage5l.authorize_send(%s)",(step,)) is True
    def settle(self,step,actual,accepted,reason): return self._call("SELECT stage5l.settle(%s,%s,%s,%s)",(step,actual,accepted,reason)) is True
    def block(self,reason="SESSION_BLOCKED"): return self._call("SELECT stage5l.block(%s)",(reason,)) is True
    def finish(self,rows): return self._call("SELECT stage5l.finish(%s::jsonb)",(json.dumps(rows,separators=(",",":")),)) is True
    def purge(self): return self._call("SELECT stage5l.purge_expired()")

def run_live(env=None):
    e=os.environ if env is None else env
    if any(e.get(n)!=v for n,v in REQUIRED.items()): return "DISARMED"
    key=e.get("STAGE5D_KEEPA_API_KEY");dsn=e.get("STAGE5D_LEDGER_URL")
    if not key or not re.fullmatch(r"[A-Za-z0-9_-]{16,256}",key) or not dsn: return "CREDENTIALS_NOT_CONFIGURED"
    from stage4_service import _connect
    ledger=RecoveryLedger(lambda:_connect(dsn,"monitor_ingestion"))
    result=k._execute(ledger,lambda p,d,g:k.exchange(p,key,d,g))
    return SUCCESS if result==k.SUCCESS else result

def purge(env=None):
    e=os.environ if env is None else env
    if e.get("STAGE5L_RETENTION_ENABLED")!="true": return "DISARMED"
    dsn=e.get("STAGE5D_LEDGER_URL")
    if not dsn:return "LEDGER_NOT_CONFIGURED"
    try:
        from stage4_service import _connect
        count=RecoveryLedger(lambda:_connect(dsn,"monitor_ingestion")).purge()
        return PURGED if type(count) is int and count>=0 else "RETENTION_REVIEW_REQUIRED"
    except Exception:return "RETENTION_REVIEW_REQUIRED"

def report():
    prior=k.report()
    return dict(stage="5L",status="OFFLINE_SETTLEMENT_RECOVERY_READY_NOT_AUTHORIZED",
                evidence_kind="SYNTHETIC_ONLY",cases=prior["cases"],default_live=run_live({}),
                default_purge=purge({}),provider_requests=0,paid_calls=0,production_database_writes=0,
                max_requests=6,activation_window_minutes=15,minimum_claim_runway_minutes=5,
                retention_coverage_margin_seconds=60,dispatch_stop_margin_seconds=90,
                transport_stop_margin_seconds=60,prior_ledger_reset=False,
                category_registration_enabled=False,commercial_research_enabled=False,
                purchases_enabled=False,production_ready=False)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--mode",choices=("offline","live","purge"),default="offline")
    p.add_argument("--output",type=Path);a=p.parse_args()
    if a.mode=="offline":
        r=report()
        if a.output:a.output.write_text(json.dumps(r,indent=2,sort_keys=True)+"\n")
        print(r["status"]);return 0
    try:code=run_live() if a.mode=="live" else purge()
    except Exception:code="RUNTIME_UNCONFIRMED_NO_RETRY"
    print(code);return 0 if code in (SUCCESS,PURGED) else 1

if __name__=="__main__":raise SystemExit(main())
