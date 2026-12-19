import os
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from stage5i_category_verification import BatchLedger
DSN="postgresql://postgres:postgres@127.0.0.1:5432/stage5i_test"

@unittest.skipUnless(os.environ.get("STAGE5I_LOCAL_PG")=="1","disposable PostgreSQL required")
class BatchPostgres(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import psycopg
        cls.pg=psycopg
        with cls.pg.connect(DSN,autocommit=True) as conn:
            # Test roles are cluster-wide; the preceding 5G suite may have
            # created them in the same disposable service.
            for role in ("monitor_ingestion","monitor_reader"):
                if not conn.execute("SELECT EXISTS(SELECT 1 FROM pg_roles WHERE rolname=%s)",(role,)).fetchone()[0]:
                    conn.execute("CREATE ROLE "+role+" NOLOGIN")
            for name in ("stage5d_commissioning.sql","stage5e_private_evidence.sql","stage5g_root_recovery.sql","stage5i_batch_verification.sql"):
                conn.execute(Path("sql",name).read_text())
    def owner(self): return self.pg.connect(DSN)
    def connect(self):
        c=self.owner(); c.execute("SET ROLE monitor_ingestion");c.commit();return c
    def setUp(self):
        with self.owner() as c:
            c.execute("UPDATE stage5d.control SET state='BLOCKED',reserved=2,claimed_at=clock_timestamp(),finished_at=clock_timestamp(),first_actual=NULL,second_actual=NULL")
            c.execute("UPDATE stage5e.policy SET last_purge_at=clock_timestamp()")
            c.execute("UPDATE stage5g.root_recovery SET state='BLOCKED',reason='INVALID_ROOT_RESPONSE',actual=1,reserved=1,claimed_at=clock_timestamp()-interval '2 seconds',dispatched_at=clock_timestamp()-interval '1 second',finished_at=clock_timestamp()")
            c.execute("UPDATE stage5i.batch_verification SET state='DISARMED',approved=false,prior_reviewed=false,cost_reviewed=false,terms_reference=NULL,renewal_at=NULL,expires_at=NULL,balance_attested=NULL,reserved=0,claimed_at=NULL,dispatched_at=NULL,finished_at=NULL,reason=NULL,actual=NULL")
        self.ledger=BatchLedger(self.connect)
    def arm(self):
        with self.owner() as c:
            c.execute("UPDATE stage5i.batch_verification SET state='ARMED',approved=true,prior_reviewed=true,cost_reviewed=true,terms_reference='DISPOSABLE',renewal_at=clock_timestamp()+interval '10 days',expires_at=clock_timestamp()+interval '30 minutes',balance_attested=1")
    def test_default_disarmed(self): self.assertIsNone(self.ledger.claim())
    def test_single_concurrent_claim_and_send(self):
        self.arm()
        with ThreadPoolExecutor(max_workers=5) as pool:
            self.assertEqual(sum(r is not None for r in pool.map(lambda _:self.ledger.claim(),range(5))),1)
            self.assertEqual(sum(pool.map(lambda _:self.ledger.authorize_send(),range(5))),1)
        self.assertTrue(self.ledger.finish("BATCH_CHAIN_MATCH_REVIEW_ONLY",1))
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
        self.assertFalse(self.ledger.finish("BATCH_CHAIN_MATCH_REVIEW_ONLY",2))
        self.assertTrue(self.ledger.finish("HTTP_ACCESS_NOT_GRANTED",None))
    def test_no_success_before_send(self):
        self.arm();self.ledger.claim()
        self.assertFalse(self.ledger.finish("BATCH_CHAIN_MATCH_REVIEW_ONLY",1))
        self.assertTrue(self.ledger.finish("TLS_FAILURE",None))
    def test_permissions(self):
        c=self.connect()
        try:
            with self.assertRaises(self.pg.errors.InsufficientPrivilege):
                c.execute("UPDATE stage5i.batch_verification SET state='ARMED'")
        finally: c.close()
    def test_original_attempt_preserved(self):
        with self.owner() as c: before=c.execute("SELECT * FROM stage5d.control").fetchone()
        self.arm();self.ledger.claim();self.ledger.authorize_send();self.ledger.finish("INVALID_JSON",None)
        with self.owner() as c: after=c.execute("SELECT * FROM stage5d.control").fetchone()
        self.assertEqual(before,after)
    def test_expiry_blocks(self):
        self.arm()
        with self.owner() as c: c.execute("UPDATE stage5i.batch_verification SET expires_at=clock_timestamp()-interval '1 second'")
        self.assertIsNone(self.ledger.claim())
    def test_uncertain_dispatch_no_replay(self):
        self.arm();self.ledger.claim();self.ledger.authorize_send()
        self.assertIsNone(self.ledger.claim())
        self.assertFalse(self.ledger.authorize_send())
    def test_cost_known_failed_validation(self):
        self.arm();self.ledger.claim();self.ledger.authorize_send()
        self.assertTrue(self.ledger.finish("WRONG_MARKET",1))
        with self.owner() as c:
            self.assertEqual(c.execute("SELECT state,actual FROM stage5i.batch_verification").fetchone(),("BLOCKED",1))
    def test_prior_root_incomplete(self):
        self.arm()
        with self.owner() as c: c.execute("UPDATE stage5g.root_recovery SET state='DISPATCHED',finished_at=NULL")
        self.assertIsNone(self.ledger.claim())
    def test_prior_root_cost_unknown(self):
        self.arm()
        with self.owner() as c: c.execute("UPDATE stage5g.root_recovery SET actual=NULL")
        self.assertIsNone(self.ledger.claim())
    def test_prior_root_reason_wrong(self):
        self.arm()
        with self.owner() as c: c.execute("UPDATE stage5g.root_recovery SET reason='INVALID_JSON'")
        self.assertIsNone(self.ledger.claim())
    def test_prior_root_preserved(self):
        with self.owner() as c: before=c.execute("SELECT * FROM stage5g.root_recovery").fetchone()
        self.arm();self.ledger.claim();self.ledger.authorize_send()
        self.assertTrue(self.ledger.finish("MISSING_REQUESTED_CATEGORY",1))
        with self.owner() as c: after=c.execute("SELECT * FROM stage5g.root_recovery").fetchone()
        self.assertEqual(before,after)
    def test_reader_and_public_no_execute(self):
        with self.owner() as c:
            for role in ("monitor_reader",):
                self.assertFalse(c.execute("SELECT has_function_privilege(%s,'stage5i.claim()','EXECUTE')",(role,)).fetchone()[0])
            self.assertFalse(c.execute("SELECT has_function_privilege('monitor_ingestion','stage5i.ready()','EXECUTE')").fetchone()[0])
    def test_no_balance_or_terms(self):
        self.arm()
        with self.owner() as c: c.execute("UPDATE stage5i.batch_verification SET terms_reference=NULL")
        self.assertIsNone(self.ledger.claim())
    def test_revoked_after_claim(self):
        self.arm();self.assertIsNotNone(self.ledger.claim())
        with self.owner() as c: c.execute("UPDATE stage5g.root_recovery SET actual=NULL")
        self.assertFalse(self.ledger.authorize_send())
    def test_renewal_margin(self):
        self.arm()
        with self.owner() as c: c.execute("UPDATE stage5i.batch_verification SET renewal_at=clock_timestamp()+interval '1 day'")
        self.assertIsNone(self.ledger.claim())
if __name__=="__main__": unittest.main()
