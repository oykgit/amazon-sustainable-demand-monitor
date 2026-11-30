"""Disposable PostgreSQL operational ledger; no production credentials."""
import json
from datetime import datetime, timezone, timedelta
from phase40f_postgres import PostgresQueue, disposable_schema
from phase42_operations import Operations, DDL, report, SAFETY

class PostgresOperations(Operations):
    def __init__(self,name):
        self.q=PostgresQueue(name)
        try:
            with self.q.transaction():
                for sql in DDL.split(';'):
                    if sql.strip():self.q.conn.execute(sql)
        except BaseException:
            self.q.close(); raise

def demonstration():
    r=report(); now=datetime(2026,11,30,tzinfo=timezone.utc)
    with disposable_schema() as name:
        o=PostgresOperations(name)
        try:first=o.persist(r,now)
        finally:o.close()
        o=PostgresOperations(name)
        try:repeat=o.persist(r,now); nextday=o.persist(r,now+timedelta(days=1)); latest=o.latest()
        finally:o.close()
    return dict(phase='4.2',mode='DISPOSABLE_POSTGRES_PREVIEW',first=first,repeat=repeat,nextday=nextday,latest=latest,emails_sent=0,provider_refresh_executed=False,**SAFETY)

if __name__=='__main__': print(json.dumps(demonstration(),indent=2,allow_nan=False))
