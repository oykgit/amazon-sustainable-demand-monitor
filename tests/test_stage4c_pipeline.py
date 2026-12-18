import concurrent.futures
import json
import os
import sqlite3
import tempfile
import unittest
from datetime import datetime,timedelta,timezone
from pathlib import Path
from unittest.mock import Mock,patch

from phase51c_assessment import example
from stage4b_ledger import SCHEMA
from stage4c_pipeline import IntegratedLedger,RESEARCH_SCHEMA,rehearse,run_live_day

START=datetime(2026,12,20,tzinfo=timezone.utc)
A="TEST000001"
B="TEST000002"

def fixture(spec,now=START,asins=(A,)):
    if spec.kind=="finder":
        return json.dumps(dict(tokensConsumed=11,tokensLeft=100,asinList=list(asins),totalResults=len(asins))).encode()
    return json.dumps(dict(tokensConsumed=len(spec.asins),tokensLeft=100,
                           products=[dict(example(now),asin=a) for a in spec.asins])).encode()

def seed(c,start,execute):
    execute(c,"INSERT INTO stage4_pilot_control VALUES (1,?,?,'TEST_ONLY',1,1,100)",
            (start.isoformat(),(start+timedelta(days=31)).isoformat()))
    execute(c,"INSERT INTO stage4_research_policy VALUES (1,'FIXTURE_ONLY','synthetic terms only',?)",
            ((start+timedelta(days=30)).isoformat(),))
    execute(c,"INSERT INTO stage4_categories VALUES (123)",())

class Stage4C(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.path=Path(self.tmp.name)/"test.sqlite";self.now=START
        with self.connect() as c:
            c.executescript(SCHEMA+RESEARCH_SCHEMA)
            seed(c,START,lambda c,q,p:c.execute(q,p))
        self.ledger=IntegratedLedger(self.connect,dialect="sqlite",test_clock=lambda:self.now)

    def connect(self): return sqlite3.connect(self.path,timeout=10)
    def fetch(self,spec): return fixture(spec,self.now)
    def test_entire_pipeline(self):
        r=rehearse(self.ledger,self.fetch)
        self.assertEqual((r["discovery"],r["history"]),("COMPLETE","COMPLETE"))
        p=r["report"]["candidates"][0]
        self.assertEqual(p["state"],"ASSESSED")
        self.assertEqual(p["assessment"]["coverage_months"]["sales_rank"],12)
        self.assertEqual(p["assessment"]["evidence_kind"],"SIMULATED")
        self.assertFalse(p["commercial_eligible"])
        self.assertEqual(r["report"]["verified_opportunities"],0)
        self.assertEqual(r["report"]["ledger"]["COMPLETE"]["reserved"],24)
        self.assertEqual(r["paid_requests"],0)

    def test_same_day_replay_no_provider_calls(self):
        first=rehearse(self.ledger,self.fetch)
        fetch=Mock(side_effect=RuntimeError())
        replay=rehearse(self.ledger,fetch)
        fetch.assert_not_called()
        self.assertEqual(first["report"],replay["report"])

    def test_next_day_only_new_asin(self):
        rehearse(self.ledger,self.fetch)
        self.now+=timedelta(days=1)
        requests=[]
        def fetch(spec):
            requests.append(spec)
            return fixture(spec,self.now,(A,B))
        r=rehearse(self.ledger,fetch)
        self.assertEqual(requests[1].asins,(B,))
        self.assertEqual(len(r["report"]["candidates"]),2)
        self.assertEqual(r["report"]["ledger"]["COMPLETE"]["calls"],4)

    def test_missing_product_no_retry(self):
        def fetch(spec):
            return self.fetch(spec) if spec.kind=="finder" else b'{"tokensConsumed":0,"tokensLeft":100,"products":[]}'
        r=rehearse(self.ledger,fetch)
        self.assertEqual(r["report"]["candidates"][0]["state"],"MISSING")
        self.now+=timedelta(days=1)
        self.assertEqual(rehearse(self.ledger,self.fetch)["history"],"NO_NEW_CANDIDATES")

    def test_crash_and_restart_blocks(self):
        self.ledger.claim_next("finder")
        restart=IntegratedLedger(self.connect,dialect="sqlite",test_clock=lambda:self.now)
        fetch=Mock()
        r=rehearse(restart,fetch)
        self.assertEqual(r["discovery"],"LEDGER_REVIEW_REQUIRED")
        fetch.assert_not_called()

    def test_atomic_settlement_failure(self):
        claim=self.ledger.claim_next("finder")
        with self.connect() as c:
            c.execute("CREATE TRIGGER fail_candidate BEFORE INSERT ON stage4_candidates BEGIN SELECT RAISE(ABORT,'test failure'); END")
        with self.assertRaises(sqlite3.IntegrityError):
            self.ledger.finish(claim,self.fetch(claim["spec"]))
        with self.connect() as c:
            self.assertEqual(c.execute("SELECT state FROM stage4_pilot_requests").fetchone()[0],"CLAIMED")
            self.assertEqual(c.execute("SELECT COUNT(*) FROM stage4_candidates").fetchone()[0],0)

    def test_overrun_blocks_history(self):
        r=rehearse(self.ledger,lambda spec:b'{"tokensConsumed":20,"tokensLeft":100,"asinList":[],"totalResults":0}')
        self.assertEqual(r["history"],"NOT_ATTEMPTED")
        self.assertEqual(r["report"]["status"],"REVIEW_REQUIRED")

    def test_expiry_withholds_payload(self):
        rehearse(self.ledger,self.fetch)
        self.now+=timedelta(days=30)
        self.assertEqual(self.ledger.report()["candidates"],[])
        self.assertEqual(self.ledger.report()["status"],"DATA_WITHHELD")
        self.assertEqual(self.ledger.claim_next("finder")["status"],"RESEARCH_WINDOW_CLOSED")

    def test_no_categories_no_calls(self):
        with self.connect() as c: c.execute("DELETE FROM stage4_categories")
        f=Mock();r=rehearse(self.ledger,f)
        self.assertEqual(r["discovery"],"NO_APPROVED_CATEGORIES")
        f.assert_not_called()

    def test_live_hard_gate(self):
        with patch("stage4c_pipeline._exchange") as call:
            self.assertEqual(run_live_day(self.ledger,"fake")["status"],"LIVE_RELEASE_BLOCKED")
            call.assert_not_called()

    def test_policy_mismatch(self):
        with self.connect() as c: c.execute("UPDATE stage4_research_policy SET provenance='PROVIDER_APPROVED'")
        f=Mock(); self.assertEqual(rehearse(self.ledger,f)["discovery"],"RESEARCH_DISARMED")
        f.assert_not_called()

    def test_dispatch_at_closing_margin_blocks(self):
        claim=self.ledger.claim_next("finder")
        self.now+=timedelta(hours=23,minutes=59,seconds=35)
        self.assertIsNone(self.ledger.verify_dispatch(claim,live=False))

    def test_parallel_claim(self):
        with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
            result=list(pool.map(lambda _:self.ledger.claim_next("finder")["status"],range(8)))
        self.assertEqual(result.count("RESERVED"),1)
        self.assertEqual(result.count("LEDGER_REVIEW_REQUIRED"),7)

    def test_direct_claim_rejected(self):
        self.assertEqual(self.ledger.claim(None)["status"],"USE_AUTOMATIC_SELECTION")

@unittest.skipUnless(os.environ.get("STAGE4B_DISPOSABLE_PG")=="1","isolated PostgreSQL CI only")
class Stage4CPostgres(unittest.TestCase):
    def connect(self):
        import psycopg2
        return psycopg2.connect(host="127.0.0.1",port=5432,dbname="stage4test",user="stage4test",password="stage4test",connect_timeout=5)

    def test_migration_and_integrated_role_permissions(self):
        conn=self.connect()
        try:
            with conn,conn.cursor() as c:
                c.execute("SELECT current_database(),current_user")
                self.assertEqual(c.fetchone(),("stage4test","stage4test"))
                c.execute("DROP VIEW IF EXISTS public.stage4_commissioning_status")
                c.execute("DROP TABLE IF EXISTS public.stage4_candidates,public.stage4_categories,public.stage4_research_policy,public.stage4_pilot_requests,public.stage4_pilot_control")
                c.execute("CREATE ROLE monitor_ingestion NOLOGIN")
                c.execute("CREATE ROLE monitor_reader NOLOGIN")
            with conn,conn.cursor() as c:
                c.execute(Path("migrations/stage4c_research.sql").read_text())
                c.execute("SELECT clock_timestamp()")
                now=c.fetchone()[0].astimezone(timezone.utc)
                start=now.replace(hour=0,minute=0,second=0,microsecond=0)
                seed(c,start,lambda c,q,p:c.execute(q.replace("?","%s"),p))
                c.execute("SELECT has_column_privilege('monitor_ingestion','stage4_pilot_control','balance','UPDATE'),has_column_privilege('monitor_ingestion','stage4_pilot_control','mode','UPDATE'),has_table_privilege('monitor_ingestion','stage4_candidates','DELETE')")
                self.assertEqual(c.fetchone(),(True,False,False))
                c.execute("SELECT has_table_privilege('monitor_reader','stage4_commissioning_status','SELECT'),has_table_privilege('monitor_reader','stage4_candidates','SELECT'),has_table_privilege('monitor_reader','stage4_pilot_control','UPDATE')")
                self.assertEqual(c.fetchone(),(True,False,False))
                c.execute("SET LOCAL ROLE monitor_reader")
                c.execute("SELECT mode,request_count,reserved_tokens FROM stage4_commissioning_status")
                self.assertEqual(c.fetchone(),("TEST_ONLY",0,0))
            def restricted():
                con=self.connect()
                con.autocommit=True
                with con.cursor() as c: c.execute("SET ROLE monitor_ingestion")
                con.autocommit=False
                return con
            ledger=IntegratedLedger(restricted,dialect="postgres")
            r=rehearse(ledger,lambda spec:fixture(spec,now))
            self.assertEqual((r["discovery"],r["history"]),("COMPLETE","COMPLETE"))
            self.assertEqual(len(r["report"]["candidates"]),1)
        finally: conn.close()
