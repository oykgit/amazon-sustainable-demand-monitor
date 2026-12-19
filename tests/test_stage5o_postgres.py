import os
import unittest
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from stage5o_product_discovery import Ledger
import test_stage5n_postgres as prior_fixture

@unittest.skipUnless(os.environ.get("STAGE5O_LOCAL_PG")=="1","disposable PostgreSQL required")
class ProductPostgres(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import psycopg
        cls.pg=psycopg
        cls.dsn="postgresql://postgres:postgres@127.0.0.1:5432/stage5o_test"
        with cls.pg.connect(cls.dsn,autocommit=True) as c:
            for role in ("monitor_ingestion","monitor_reader"):
                if not c.execute("SELECT EXISTS(SELECT 1 FROM pg_roles WHERE rolname=%s)",(role,)).fetchone()[0]:c.execute("CREATE ROLE "+role+" NOLOGIN")
            for name in ("stage5d_commissioning.sql","stage5e_private_evidence.sql","stage5g_root_recovery.sql","stage5i_batch_verification.sql","stage5k_live_discovery.sql","stage5l_evidence_settlement.sql","stage5n_category_validation.sql","stage5o_product_discovery.sql"):
                c.execute(Path("sql",name).read_text())
    def owner(self):return self.pg.connect(self.dsn)
    def connect(self):
        c=self.owner();c.execute("SET ROLE monitor_ingestion");c.commit();return c
    def setUp(self):
        # Reuse the complete prior-ledger setup, not its test methods.
        prior_fixture.SessionPostgres.setUp(self)
        with self.owner() as c:
            c.execute("UPDATE stage5n.session SET state='COMPLETE',approved=true,reserved=4,dispatched=4,settled=4,claimed_at=clock_timestamp()-interval '2 hours',finished_at=clock_timestamp()-interval '119 minutes',expires_at=clock_timestamp()-interval '110 minutes',evidence_until=clock_timestamp()-interval '1 hour',end_reason='FINISHED_REVIEW_REQUIRED',last_purge_at=clock_timestamp()")
            c.execute("INSERT INTO stage5n.attempts(step,dispatched_at,settled_at,actual,accepted,reason) SELECT x,clock_timestamp()-interval '119 minutes 50 seconds',clock_timestamp()-interval '119 minutes 40 seconds',1,true,'ENVELOPE_ACCEPTED' FROM generate_series(1,4) x")
            c.execute("DELETE FROM stage5o.evidence");c.execute("DELETE FROM stage5o.attempts")
            c.execute("UPDATE stage5o.session SET state='DISARMED',approved=false,prior_reviewed=false,cost_reviewed=false,terms_reference=NULL,renewal_at=NULL,expires_at=NULL,evidence_until=NULL,last_purge_at=NULL,balance_attested=NULL,reserved=0,dispatched=0,settled=0,claimed_at=NULL,finished_at=NULL,end_reason=NULL")
        self.ledger=Ledger(self.connect)
    def arm(self):
        self.ledger.purge()
        with self.owner() as c:
            c.execute("UPDATE stage5o.session SET state='ARMED',approved=true,prior_reviewed=true,cost_reviewed=true,terms_reference='DISPOSABLE',renewal_at=clock_timestamp()+interval '10 days',expires_at=clock_timestamp()+interval '12 minutes',evidence_until=clock_timestamp()+interval '1 hour',balance_attested=36")
    def progress(self,n):
        self.arm();self.assertIsNotNone(self.ledger.claim())
        for step in range(1,n+1):
            cost=10 if step<4 else 1
            self.assertTrue(self.ledger.authorize_send(step,cost))
            self.assertTrue(self.ledger.settle(step,cost,True,"ENVELOPE_ACCEPTED"))
    def row(self):return dict(family="cleaning_brush",result_code="PRELIMINARY_DEMAND_REVIEW",asin="B000000001",months=12,signal_months=10,price_pence=1500,offer_count=3,cost_ceiling_pence=500)
    def test_disarmed(self):self.assertIsNone(self.ledger.claim())
    def test_concurrent_claim(self):
        self.arm()
        with ThreadPoolExecutor(max_workers=5) as pool:
            self.assertEqual(sum(r is not None for r in pool.map(lambda _:self.ledger.claim(),range(5))),1)
            self.assertEqual(sum(pool.map(lambda _:self.ledger.authorize_send(1,10),range(5))),1)
    def test_cost_lock(self):
        self.arm();self.ledger.claim()
        self.assertFalse(self.ledger.authorize_send(1,11));self.assertFalse(self.ledger.authorize_send(2,10))
        self.assertTrue(self.ledger.authorize_send(1,10))
        self.assertFalse(self.ledger.settle(1,11,True,"ENVELOPE_ACCEPTED"))
        self.assertTrue(self.ledger.settle(1,11,False,"RESPONSE_REJECTED"))
        self.assertFalse(self.ledger.authorize_send(2,10))
    def test_finish(self):
        self.progress(4);self.assertTrue(self.ledger.finish([self.row()]));self.assertIsNone(self.ledger.claim())
        with self.owner() as c:self.assertEqual(c.execute("SELECT count(*) FROM stage5o.read_private_evidence()").fetchone()[0],1)
    def test_empty(self):
        self.progress(3);self.assertFalse(self.ledger.finish([self.row()]));self.assertTrue(self.ledger.finish([]))
    def test_no_early_finish(self):
        self.progress(2);self.assertFalse(self.ledger.finish([]))
    def test_no_extra_payload(self):
        self.progress(4);r=self.row();r["raw"]="private"
        self.assertFalse(self.ledger.finish([r]))
    def test_retention(self):
        self.progress(4);self.assertTrue(self.ledger.finish([self.row()]))
        with self.owner() as c:
            c.execute("UPDATE stage5o.session SET approved=false")
            self.assertEqual(c.execute("SELECT count(*) FROM stage5o.read_private_evidence()").fetchone()[0],0)
        self.assertEqual(self.ledger.purge(),1)
    def test_prior_retention(self):
        self.arm()
        with self.owner() as c:c.execute("UPDATE stage5n.session SET evidence_until=clock_timestamp()+interval '1 hour'")
        self.assertIsNone(self.ledger.claim())
    def test_permissions(self):
        with self.owner() as c:
            self.assertFalse(c.execute("SELECT has_table_privilege('monitor_ingestion','stage5o.evidence','SELECT,INSERT,UPDATE,DELETE')").fetchone()[0])
            self.assertFalse(c.execute("SELECT has_function_privilege('monitor_ingestion','stage5o.read_private_evidence()','EXECUTE')").fetchone()[0])
            self.assertFalse(c.execute("SELECT has_function_privilege('monitor_reader','stage5o.claim()','EXECUTE')").fetchone()[0])
