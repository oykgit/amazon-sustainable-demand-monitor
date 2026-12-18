"""Independent, opt-in retention job. No provider, email, or purchase transport."""
import json
import os
from contextlib import closing

def run(env=None, *, connect=None):
    env=os.environ if env is None else env
    # Deliberately independent of RESEARCH_ENABLED, subscription or provider key.
    if env.get("STAGE4_RETENTION_ENABLED")!="true":
        return {"status":"DISARMED","expired_rows_deleted":0,"provider_requests":0}
    dsn=env.get("DATABASE_INGESTION_URL")
    if not dsn:
        return {"status":"RETENTION_CONFIGURATION_MISSING","provider_requests":0}
    if connect is None:
        from stage4_service import _connect
        connect=_connect
    try:
        with closing(connect(dsn,"monitor_ingestion")) as conn:
            with conn,conn.cursor() as c:
                c.execute("SET LOCAL statement_timeout = '30s'")
                c.execute("SET LOCAL lock_timeout = '5s'")
                c.execute("SELECT deleted_count,due_remaining FROM public.stage4_purge_expired()")
                rows=c.fetchall()
                if len(rows)!=1 or len(rows[0])!=2 or any(type(v) is not int or v<0 for v in rows[0]):
                    raise ValueError("INVALID_RETENTION_RESULT")
                deleted,due=rows[0]
        return {"status":"RETENTION_PASSED" if due==0 else "RETENTION_REVIEW_REQUIRED",
                "expired_rows_deleted":deleted,"due_remaining":due,"provider_requests":0}
    except Exception:
        # Never log connection strings, SQL error detail or product identifiers.
        return {"status":"RETENTION_REVIEW_REQUIRED","provider_requests":0}

def main():
    report=run()
    print(json.dumps(report,sort_keys=True))
    return 0 if report["status"] in ("DISARMED","RETENTION_PASSED") else 1

if __name__=="__main__":
    raise SystemExit(main())
