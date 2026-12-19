import os
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from stage5g_recovery import RecoveryLedger
DSN="postgresql://postgres:postgres@127.0.0.1:5432/stage5g_test"

@unittest.skipUnless(os.environ.get("STAGE5G_LOCAL_PG")=="1","disposable PostgreSQL required")
class RecoveryPostgres(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import psycopg
        cls.pg=psycopg
        with cls.pg.connect(DSN,autocommit=True) as conn:
            conn.execute("CREATE ROLE monitor_ingestion NOLOGIN")
            conn.execute("CREATE ROLE monitor_reader NOLOGIN")
            for name in ("stage5d_commissioning.sql","stage5e_private_evidence.sql","stage5g_root_recovery.sql"):
                conn.execute(Path("sql",name).read_text())
    def owner(self): return self.pg.connect(DSN)
    def connect(self):
        c=self.owner(); c.execute("SET ROLE monitor_ingestion");c.commit();return c
    def setUp(self):
        with self.owner() as c:
            c.execute("UPDATE stage5d.control SET state='BLOCKED',reserved=2,claimed_at=clock_timestamp(),finished_at=clock_timestamp(),first_actual=NULL,second_actual=NULL")
            c.execute("UPDATE stage5e.policy SET last_purge_at=clock_timestamp()")
            c.execute("UPDATE stage5g.root_recovery SET state='DISARMED',approved=false,prior_reviewed=false,cost_reviewed=false,terms_reference=NULL,renewal_at=NULL,expires_at=NULL,balance_attested=NULL,reserved=0,claimed_at=NULL,dispatched_at=NULL,finished_at=NULL,reason=NULL,actual=NULL")
        self.ledger=RecoveryLedger(self.connect)
    def arm(self):
        with self.owner() as c:
            c.execute("UPDATE stage5g.root_recovery SET state='ARMED',approved=true,prior_reviewed=true,cost_reviewed=true,terms_reference='DISPOSABLE',renewal_at=clock_timestamp()+interval '10 days',expires_at=clock_timestamp()+interval '30 minutes',balance_attested=1")
    def test_default_disarmed(self): self.assertIsNone(self.ledger.claim())
    def test_single_concurrent_claim_and_send(self):
        self.arm()
        with ThreadPoolExecutor(max_workers=5) as pool:
            self.assertEqual(sum(r is not None for r in pool.map(lambda _:self.ledger.claim(),range(5))),1)
            self.assertEqual(sum(pool.map(lambda _:self.ledger.authorize_send(),range(5))),1)
        self.assertTrue(self.ledger.finish("ENVELOPE_ACCEPTED",1))
        self.assertIsNone(self.ledger.claim())
        self.assertFalse(self.ledger.authorize_send())
    def test_prior_not_blocked(self):
        self.arm()
        with self.owner() as c: c.execute("UPDATE stage5d.control SET state='DISARMED'")
        self.assertIsNone(self.ledger.claim())
    def test_stale_purge(self):
        self.arm()
        with self.owner() as c: c.execute("UPDATE stage5e.policy SET last_purge_at=clock_timestamp()-interval '31 minutes'")
        self.assertIsNone(self.ledger.claim())
    def test_stale_gate_after_claim(self):
        self.arm(); self.assertIsNotNone(self.ledger.claim())
        with self.owner() as c: c.execute("UPDATE stage5e.policy SET last_purge_at=clock_timestamp()-interval '31 minutes'")
        self.assertFalse(self.ledger.authorize_send())
        self.assertTrue(self.ledger.finish("DISPATCH_BLOCKED",None))
    def test_invalid_reason(self):
        self.arm(); self.ledger.claim();self.ledger.authorize_send()
        self.assertFalse(self.ledger.finish("secret text",1))
        self.assertFalse(self.ledger.finish("ENVELOPE_ACCEPTED",2))
        self.assertTrue(self.ledger.finish("HTTP_ACCESS_NOT_GRANTED",None))
    def test_no_success_before_send(self):
        self.arm();self.ledger.claim()
        self.assertFalse(self.ledger.finish("ENVELOPE_ACCEPTED",1))
        self.assertTrue(self.ledger.finish("TLS_FAILURE",None))
    def test_permissions(self):
        c=self.connect()
        try:
            with self.assertRaises(self.pg.errors.InsufficientPrivilege):
                c.execute("UPDATE stage5g.root_recovery SET state='ARMED'")
        finally: c.close()
    def test_original_attempt_preserved(self):
        with self.owner() as c: before=c.execute("SELECT * FROM stage5d.control").fetchone()
        self.arm();self.ledger.claim();self.ledger.authorize_send();self.ledger.finish("INVALID_JSON",None)
        with self.owner() as c: after=c.execute("SELECT * FROM stage5d.control").fetchone()
        self.assertEqual(before,after)
    def test_expiry_blocks(self):
        self.arm()
        with self.owner() as c: c.execute("UPDATE stage5g.root_recovery SET expires_at=clock_timestamp()-interval '1 second'")
        self.assertIsNone(self.ledger.claim())
    def test_uncertain_dispatch_no_replay(self):
        self.arm();self.ledger.claim();self.ledger.authorize_send()
        self.assertIsNone(self.ledger.claim())
        self.assertFalse(self.ledger.authorize_send())
    def test_cost_known_failed_validation(self):
        self.arm();self.ledger.claim();self.ledger.authorize_send()
        self.assertTrue(self.ledger.finish("WRONG_MARKET",1))
        with self.owner() as c:
            self.assertEqual(c.execute("SELECT state,actual FROM stage5g.root_recovery").fetchone(),("BLOCKED",1))
if __name__=="__main__": unittest.main()
