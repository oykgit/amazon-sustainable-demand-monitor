"""Disarmed source operations. No production schema installation from this CLI."""
import argparse
import json
import os
from datetime import datetime,timezone,timedelta
from stage5d_commissioning import PostgresLedger
from stage5p_operations import connection
from expanded_commercial_sources import collect_one

class SourceLedger(PostgresLedger):
    def candidate(self):return self._call("SELECT expanded_commercial_source.candidate()")
    def claim(self,asin,deadline,cap):
        return self._call("SELECT expanded_commercial_source.claim(%s,%s,%s)",(asin,deadline,cap)) is True
    def permit(self,op):return self._call("SELECT expanded_commercial_source.permit(%s)",(op,)) is True
    def settle(self,op,accepted):return self._call("SELECT expanded_commercial_source.settle(%s,%s)",(op,accepted)) is True
    def finish(self,summary):return self._call("SELECT expanded_commercial_source.finish(%s::jsonb)",(json.dumps(summary),)) is True
    def block(self):return self._call("SELECT expanded_commercial_source.block()") is True
    def purge(self):return self._call("SELECT expanded_commercial_source.purge()")
    def preview(self):return self._call("SELECT expanded_commercial_source.preview()")

def run(env=None):
    e=os.environ if env is None else env
    # Must be enabled only after production schema and terms/cost review.
    if e.get("COMMERCIAL_SOURCE_RETENTION_ENABLED")!="true" or e.get("COMMERCIAL_SOURCE_ENABLED")!="true" or e.get("COMMERCIAL_SOURCE_APPROVAL")!="AUTHORIZE_ONE_COMMERCIAL_READ_ONLY_REVIEW":
        return "DISARMED"
    try:
        ledger=SourceLedger(connection(e))
        candidate=ledger.candidate()
        if candidate is None:return "NO_AUTHORIZED_CANDIDATE"
        # Claim deadline is bounded by the source policy as well as candidate expiry.
        result=collect_one(candidate,e,ledger,datetime.now(timezone.utc)+timedelta(minutes=5))
        return result["status"]
    except Exception:return "UNCERTAIN_OR_BLOCKED_NO_RETRY"

def purge_if_installed(connect):
    ledger=SourceLedger(connect)
    exists=ledger._call("SELECT to_regprocedure('expanded_commercial_source.purge()') IS NOT NULL")
    if exists is False:return False
    if exists is not True:return False
    n=ledger.purge()
    return type(n) is int and n>=0

def preview(env=None):
    e=os.environ if env is None else env
    if e.get("COMMERCIAL_SOURCE_DASHBOARD_ENABLED")!="true":return None
    try:return SourceLedger(connection(e,"DATABASE_READER_URL","monitor_reader")).preview()
    except Exception:return None

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--mode",choices=("live","purge"),required=True);a=p.parse_args()
    if a.mode=="live": status=run()
    else:
        try:
            status="SOURCE_RETENTION_CHECKED" if os.environ.get("COMMERCIAL_SOURCE_RETENTION_ENABLED")=="true" and purge_if_installed(connection(os.environ)) else "SOURCE_RETENTION_DISABLED_OR_NOT_READY"
        except Exception:status="SOURCE_RETENTION_DISABLED_OR_NOT_READY"
    print(status)
    raise SystemExit(0 if status in ("DISARMED","NO_AUTHORIZED_CANDIDATE","SOURCE_LEADS_READY_REVIEW_REQUIRED","SOURCE_RETENTION_CHECKED") else 1)
