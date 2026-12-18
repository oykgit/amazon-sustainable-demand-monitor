"""Opt-in disposable local PostgreSQL integration; never reads production URLs."""
import concurrent.futures
import os
import unittest
from datetime import datetime,timedelta,timezone

from stage4b_ledger import PilotLedger,SCHEMA
from stage4b_transport import Request

@unittest.skipUnless(os.environ.get("STAGE4B_DISPOSABLE_PG")=="1",
                     "Requires isolated GitHub Actions PostgreSQL service")
class PostgresLedgerTests(unittest.TestCase):
    def connect(self):
        import psycopg2
        return psycopg2.connect(host="127.0.0.1",port=5432,dbname="stage4test",
                                user="stage4test",password="stage4test",
                                connect_timeout=5)

    def setUp(self):
        conn=self.connect()
        try:
            with conn,conn.cursor() as c:
                c.execute("SELECT current_database(),current_user,inet_server_addr()")
                db,user,ip=c.fetchone()
                if (db,user)!=("stage4test","stage4test") or ip is None:
                    raise RuntimeError("INVALID_DISPOSABLE_DB")
                c.execute("DROP TABLE IF EXISTS public.stage4_pilot_requests,public.stage4_pilot_control")
                c.execute("SET LOCAL search_path TO public")
                c.execute(SCHEMA)
                c.execute("SELECT clock_timestamp()")
                now=c.fetchone()[0].astimezone(timezone.utc)
                start=now.replace(hour=0,minute=0,second=0,microsecond=0)
                c.execute("INSERT INTO stage4_pilot_control VALUES (1,%s,%s,'TEST_ONLY',1,1,120)",
                          (start.isoformat(),(start+timedelta(days=31)).isoformat()))
        finally:
            conn.close()
        self.ledger=PilotLedger(self.connect,dialect="postgres")

    def test_concurrent_claim_and_reconciliation(self):
        spec=Request("finder",category=123)
        with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
            outcomes=list(pool.map(lambda _:self.ledger.claim(spec),range(8)))
        winners=[r for r in outcomes if r["status"]=="RESERVED"]
        self.assertEqual(len(winners),1)
        self.assertEqual(sum(r["status"]=="LEDGER_REVIEW_REQUIRED" for r in outcomes),7)
        self.ledger.settle(winners[0]["id"],"COMPLETE",11,100)
        history=Request("history",asins=("B000000001",))
        claimed=self.ledger.claim(history)
        self.assertEqual(claimed["status"],"RESERVED")
        self.ledger.settle(claimed["id"],"UNCERTAIN",None,None)
        self.assertEqual(self.ledger.claim(Request("finder",category=456))["status"],"LEDGER_REVIEW_REQUIRED")
