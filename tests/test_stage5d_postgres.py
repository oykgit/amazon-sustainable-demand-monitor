"""Disposable PostgreSQL integration tests only; refuse any remote DSN."""
import os
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from stage5d_commissioning import PostgresLedger, _run, mock_fetch

DSN="postgresql://postgres:postgres@127.0.0.1:5432/stage5d_test"
@unittest.skipUnless(os.environ.get("STAGE5D_LOCAL_PG")=="1","disposable PostgreSQL required")
class PostgresTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import psycopg
        cls.psycopg=psycopg
        with psycopg.connect(DSN,autocommit=True) as conn:
            conn.execute("CREATE ROLE monitor_ingestion NOLOGIN")
            conn.execute(Path("sql/stage5d_commissioning.sql").read_text())
    def setUp(self):
        with self.psycopg.connect(DSN) as conn:
            conn.execute("UPDATE stage5d.control SET state='DISARMED',expires_at=NULL,cost_reviewed=false,terms_reviewed=false,initial_balance_attested=NULL,reserved=0,first_actual=NULL,second_actual=NULL,claimed_at=NULL,finished_at=NULL")
        self.ledger=PostgresLedger(self.connect)
    def connect(self):
        conn=self.psycopg.connect(DSN)
        conn.execute("SET ROLE monitor_ingestion")
        conn.commit()
        return conn
    def arm(self,expire="1 hour"):
        with self.psycopg.connect(DSN) as conn:
            conn.execute("UPDATE stage5d.control SET state='ARMED',cost_reviewed=true,terms_reviewed=true,initial_balance_attested=2,expires_at=clock_timestamp()+%s::interval",(expire,))
    def test_disarmed(self): self.assertIsNone(self.ledger.claim())
    def test_concurrent_claim(self):
        self.arm()
        with ThreadPoolExecutor(max_workers=8) as pool:
            outcomes=list(pool.map(lambda _:self.ledger.claim(),range(8)))
        self.assertEqual(sum(x is not None for x in outcomes),1)
    def test_two_mock_requests_and_replay(self):
        self.arm()
        r=_run(self.ledger,mock_fetch(),simulated=True)
        self.assertEqual(r["status"],"MOCK_LOOKUPS_ACCOUNTED")
        self.assertEqual(_run(self.ledger,mock_fetch(),simulated=True)["status"],"CLAIM_BLOCKED")
        with self.psycopg.connect(DSN) as conn:
            self.assertEqual(conn.execute("SELECT state,reserved,first_actual,second_actual FROM stage5d.control").fetchone(),("COMPLETE",2,1,1))
    def test_expired(self):
        self.arm("-1 second")
        self.assertIsNone(self.ledger.claim())
    def test_window_too_long(self):
        self.arm("25 hours")
        self.assertIsNone(self.ledger.claim())
    def test_uncertain_blocks(self):
        self.arm()
        def bad(*a): raise TimeoutError()
        self.assertEqual(_run(self.ledger,bad,simulated=True)["status"],"UNCERTAIN_OR_BLOCKED_NO_RETRY")
        self.assertIsNone(self.ledger.claim())
    def test_ingestion_cannot_reset(self):
        conn=self.connect()
        try:
            with self.assertRaises(self.psycopg.errors.InsufficientPrivilege):
                conn.execute("UPDATE stage5d.control SET state='ARMED'")
        finally: conn.close()
    def test_claimed_cannot_replay(self):
        self.arm()
        self.assertIsNotNone(self.ledger.claim()); self.assertIsNone(self.ledger.claim())
    def test_bad_settlement(self):
        self.arm()
        self.ledger.claim()
        self.assertFalse(self.ledger.root_ok(2))
        self.assertFalse(self.ledger.finish(1))
        self.assertIsNone(self.ledger.claim())

if __name__=="__main__": unittest.main()
