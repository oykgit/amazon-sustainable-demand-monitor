"""Disarmed production-facing scheduler and authenticated accounting dashboard.

No provider connection, database write or outgoing email is possible by default.
"""
import json
import os
import sys
from contextlib import closing

import stage4c_pipeline as pipeline

FIELDS=("mode","request_count","reserved_tokens","known_actual_tokens","unresolved_requests")

def _status(mode):
    return {"status":mode,"mode":None,"request_count":None,"reserved_tokens":None,
            "known_actual_tokens":None,"unresolved_requests":None,
            "provider_release":False,"verified_opportunities":0,"purchases_enabled":False}

def _connect(dsn,role):
    # The existing deployment uses psycopg 3. Force certificate verification and
    # never fall back to an administrative connection string.
    import psycopg
    import certifi
    conn=psycopg.connect(dsn,sslmode="verify-full",sslrootcert=certifi.where(),connect_timeout=8)
    try:
        with conn.cursor() as c:
            c.execute("SELECT current_user,current_database()")
            if c.fetchone()!=(role,"neondb"):
                raise RuntimeError("ROLE_OR_DATABASE_MISMATCH")
        conn.rollback()
        return conn
    except BaseException:
        conn.close()
        raise

def read_status(env=None):
    env=os.environ if env is None else env
    dsn=env.get("DATABASE_READER_URL")
    if not dsn: return _status("READER_NOT_CONFIGURED")
    try:
        with closing(_connect(dsn,"monitor_reader")) as conn:
            with conn,conn.cursor() as c:
                c.execute("SET TRANSACTION READ ONLY")
                c.execute("SET LOCAL statement_timeout = '5s'")
                c.execute("SELECT mode,request_count,reserved_tokens,known_actual_tokens,unresolved_requests "
                          "FROM public.stage4_commissioning_status")
                rows=c.fetchall()
                if len(rows)!=1: return _status("STATUS_UNAVAILABLE")
                row=rows[0]
                if row[0] not in ("DISARMED","LIVE_APPROVED","TEST_ONLY") or any(type(v) is not int or v<0 for v in row[1:]):
                    return _status("STATUS_UNAVAILABLE")
                return dict(_status("STATUS_AVAILABLE"),**dict(zip(FIELDS,row)))
    except Exception:
        return _status("STATUS_UNAVAILABLE")

def read_retention_status(env=None):
    env=os.environ if env is None else env
    dsn=env.get("DATABASE_READER_URL")
    if not dsn: return {"status":"RETENTION_NOT_CONFIGURED"}
    try:
        with closing(_connect(dsn,"monitor_reader")) as conn:
            with conn,conn.cursor() as c:
                c.execute("SET TRANSACTION READ ONLY")
                c.execute("SET LOCAL statement_timeout = '5s'")
                c.execute("SELECT last_checked_at,deleted_count,due_remaining FROM public.stage4_retention_status")
                rows=c.fetchall()
                if not rows: return {"status":"NO_RETENTION_RUN"}
                if len(rows)!=1: return {"status":"RETENTION_UNAVAILABLE"}
                checked,deleted,due=rows[0]
                from datetime import datetime,timezone,timedelta
                if any(type(n) is not int or n<0 for n in (deleted,due)) or checked.utcoffset() is None:
                    return {"status":"RETENTION_UNAVAILABLE"}
                fresh=timedelta(0)<=datetime.now(timezone.utc)-checked<=timedelta(hours=26)
                return {"status":"RETENTION_CHECKED" if fresh and due==0 else "RETENTION_REVIEW_REQUIRED",
                        "last_checked_at":checked.isoformat(),"deleted_today":deleted,"due_remaining":due}
    except Exception:
        return {"status":"RETENTION_UNAVAILABLE"}

def render_workspace(st):
    st.header("Controlled UK research pilot")
    st.caption("Operational accounting only. No verified purchase opportunities, live research or paid calls are authorized by opening this page.")
    r=read_status()
    st.info("Provider release is disabled. A subscription and separate activation are required.")
    if r["status"]!="STATUS_AVAILABLE":
        st.warning("Restricted database status is unavailable or not yet configured. No records have been changed.")
        return
    st.caption("Database campaign mode: "+r["mode"])
    cols=st.columns(3)
    for col,label,key in zip(cols,("Request reservations","Reserved tokens","Known charged tokens"),("request_count","reserved_tokens","known_actual_tokens")):
        col.metric(label,r[key])
    st.metric("Unresolved requests",r["unresolved_requests"])
    st.metric("Verified opportunities",0)
    if r["unresolved_requests"]: st.error("Review required. Do not retry an uncertain provider request.")
    st.subheader("Retention safeguards")
    retention=read_retention_status()
    st.caption("Last cleanup status: "+retention["status"])
    if "last_checked_at" in retention:
        st.caption("Last check: "+retention["last_checked_at"])
        st.metric("Expired rows removed on last audit day",retention["deleted_today"])
        st.metric("Due records remaining",retention["due_remaining"])
    if retention["status"]!="RETENTION_CHECKED":
        st.warning("Retention verification pending or requires operator review. Live research remains blocked.")

def scheduled(env=None):
    # No secret lookup, network or connection in disarmed mode.
    env=os.environ if env is None else env
    if not pipeline.LIVE_RELEASED or env.get("STAGE4_RESEARCH_ENABLED")!="true":
        return {"status":"DISARMED","provider_requests":0,"emails_sent":0,"production_writes":0}
    # This branch needs a code review and a separate owner activation.
    dsn=env.get("DATABASE_INGESTION_URL")
    key=env.get("KEEPA_API_KEY")
    if not dsn or not key: return {"status":"MISSING_APPROVED_CREDENTIALS"}
    try:
        ledger=pipeline.IntegratedLedger(lambda:_connect(dsn,"monitor_ingestion"),dialect="postgres")
        result=pipeline.run_live_day(ledger,key)
        # Never publish provider-derived product data to workflow logs/artifacts.
        if "report" not in result: return {"status":result.get("status","REVIEW_REQUIRED")}
        return {"status":"RESEARCH_REVIEW_REQUIRED" if result["report"]["status"]=="REVIEW_REQUIRED" else "RESEARCH_ACCOUNTED",
                "discovery":result["discovery"],"history":result["history"],"emails_sent":0}
    except Exception:
        return {"status":"REVIEW_REQUIRED"}

def notification_rehearsal(report):
    """Use the existing outbox with mock transport; only accounting totals travel."""
    import sqlite3
    from phase51f_reporting import notification
    from phase50g_notifications import Ledger,mock_send
    if report.get("mode")!="SIMULATED" or report.get("commercial_eligible") is not False:
        raise ValueError("SIMULATION_REQUIRED")
    payload={"mode":"SIMULATED", "candidate_count":len(report["candidates"]),
             "ledger":report["ledger"],"verified_opportunities":0,
             "actual_profit":None,"delivery":"NOT_SENT"}
    notices=[notification("DAILY_SUMMARY","STAGE4:UK",payload,report["day"]),
             notification("WEEKLY_SUMMARY","STAGE4:UK",dict(payload,aggregation="CURRENT_SNAPSHOT_ONLY"),report["week"])]
    with closing(sqlite3.connect(":memory:")) as conn:
        l=Ledger(conn);l.init()
        initial=[l.enqueue(n) for n in notices]
        replay=[l.enqueue(n) for n in notices]
        a,b=[n["notification_id"] for n in notices]
        sent=mock_send(l,a,lambda _,k:"mock-"+k)
        reconciled=l.reconcile_mock_delivery(a,"mock-"+a)
        def uncertain(_p,_k): raise TimeoutError("mock uncertainty")
        held=mock_send(l,b,uncertain)
        blocked=mock_send(l,b,lambda _,k:"mock-"+k)
        if initial!=["INSERTED"]*2 or replay!=["DUPLICATE"]*2 or sent!="MOCK_ACCEPTED" or not reconciled or held!="REVIEW_REQUIRED" or blocked!="NOT_CLAIMED":
            raise RuntimeError("NOTIFICATION_REHEARSAL_FAILED")
        return {"initial":initial,"replay":replay,"mock_delivered":reconciled,
                "uncertain":held,"retry":blocked,"actual_emails":0}

def main():
    report=scheduled()
    print(json.dumps(report,sort_keys=True))
    return 0 if report["status"] in ("DISARMED","RESEARCH_ACCOUNTED") else 1

if __name__=="__main__": sys.exit(main())
