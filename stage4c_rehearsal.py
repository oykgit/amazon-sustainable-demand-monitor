"""Generate reproducible synthetic Stage 4C commissioning evidence, no external calls."""
import argparse
import json
import sqlite3
import tempfile
from datetime import datetime,timedelta,timezone
from pathlib import Path
from phase51c_assessment import example
from stage4b_ledger import SCHEMA
from stage4c_pipeline import IntegratedLedger,RESEARCH_SCHEMA,rehearse,run_live_day
from stage4_service import notification_rehearsal

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--output",type=Path,required=True)
    args=parser.parse_args()
    start=datetime(2026,12,20,tzinfo=timezone.utc)
    with tempfile.TemporaryDirectory() as tmp:
        path=Path(tmp)/"synthetic.sqlite"
        def connect(): return sqlite3.connect(path)
        conn=connect()
        try:
            with conn:
                conn.executescript(SCHEMA+RESEARCH_SCHEMA)
                conn.execute("INSERT INTO stage4_pilot_control VALUES (1,?,?,'TEST_ONLY',1,1,100)",
                             (start.isoformat(),(start+timedelta(days=31)).isoformat()))
                conn.execute("INSERT INTO stage4_research_policy VALUES (1,'FIXTURE_ONLY','synthetic',?)",
                             ((start+timedelta(days=30)).isoformat(),))
                conn.execute("INSERT INTO stage4_categories VALUES (123)")
        finally: conn.close()
        ledger=IntegratedLedger(connect,dialect="sqlite",test_clock=lambda:start)
        def fetch(spec):
            rows=dict(asinList=["TEST000001"],totalResults=1) if spec.kind=="finder" else dict(products=[example(start)])
            return json.dumps(dict(rows,tokensConsumed=11 if spec.kind=="finder" else 1,tokensLeft=100)).encode()
        first=rehearse(ledger,fetch)
        def blocked(_): raise AssertionError("unexpected duplicate fixture request")
        repeat=rehearse(ledger,blocked)
        assert first["report"]==repeat["report"]
        assert first["report"]["verified_opportunities"]==0
        assert first["discovery"]==first["history"]=="COMPLETE"
        gate=run_live_day(ledger,"mock_only")
        assert gate["status"]=="LIVE_RELEASE_BLOCKED"
        args.output.write_text(json.dumps(dict(status="OFFLINE_COMMISSIONING_REHEARSAL_PASSED",
            first=first,replay=repeat,live_gate=gate,notification_rehearsal=notification_rehearsal(first["report"]),production_writes=0,emails_sent=0),indent=2)+"\n")
        print("OFFLINE_COMMISSIONING_REHEARSAL_PASSED")
if __name__=="__main__": main()
