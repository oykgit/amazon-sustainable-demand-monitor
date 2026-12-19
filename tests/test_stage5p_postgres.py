import os
import unittest
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from stage5p_operations import Ledger
import test_stage5o_postgres as prior_fixture

@unittest.skipUnless(os.environ.get("STAGE5P_LOCAL_PG")=="1","disposable PostgreSQL required")
class CampaignPostgres(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import psycopg
        cls.pg=psycopg;cls.dsn="postgresql://postgres:postgres@127.0.0.1:5432/stage5p_test"
        with cls.pg.connect(cls.dsn,autocommit=True) as c:
            for role in ("monitor_ingestion","monitor_reader"):
                if not c.execute("SELECT EXISTS(SELECT 1 FROM pg_roles WHERE rolname=%s)",(role,)).fetchone()[0]:c.execute("CREATE ROLE "+role+" NOLOGIN")
            for name in ("stage5d_commissioning.sql","stage5e_private_evidence.sql","stage5g_root_recovery.sql","stage5i_batch_verification.sql","stage5k_live_discovery.sql","stage5l_evidence_settlement.sql","stage5n_category_validation.sql","stage5o_product_discovery.sql","stage5p_operations.sql"):
                c.execute(Path("sql",name).read_text())
    def owner(self):return self.pg.connect(self.dsn)
    def connect(self,role="monitor_ingestion"):
        c=self.owner();c.execute("SET ROLE "+role);c.commit();return c
    def setUp(self):
        prior_fixture.ProductPostgres.setUp(self)
        with self.owner() as c:
            c.execute("UPDATE stage5o.session SET state='COMPLETE',approved=true,reserved=36,dispatched=4,settled=4,claimed_at=clock_timestamp()-interval '3 hours',finished_at=clock_timestamp()-interval '179 minutes',expires_at=clock_timestamp()-interval '165 minutes',evidence_until=clock_timestamp()-interval '1 hour',end_reason='FINISHED_REVIEW_REQUIRED',last_purge_at=clock_timestamp()")
            c.execute("INSERT INTO stage5o.attempts(step,planned,dispatched_at,settled_at,actual,accepted,reason) SELECT x,CASE WHEN x<4 THEN 10 ELSE 6 END,clock_timestamp()-interval '179 minutes 50 seconds',clock_timestamp()-interval '179 minutes 40 seconds',CASE WHEN x<4 THEN 10 ELSE 6 END,true,'ENVELOPE_ACCEPTED' FROM generate_series(1,4) x")
            c.execute("DELETE FROM stage5p.evidence");c.execute("DELETE FROM stage5p.attempts");c.execute("DELETE FROM stage5p.runs");c.execute("DELETE FROM stage5p.outbox")
            c.execute("UPDATE stage5p.policy SET state='DISARMED',approved=false,cost_reviewed=false,prior_reviewed=false,terms_reference=NULL,renewal_at=NULL,starts_at=NULL,ends_at=NULL,balance_attested=NULL,email_approved=false,last_purge_at=NULL")
        self.ledger=Ledger(self.connect)
    def arm(self):
        self.ledger.purge()
        with self.owner() as c:
            c.execute("UPDATE stage5p.policy SET state='ARMED',approved=true,cost_reviewed=true,prior_reviewed=true,terms_reference='DISPOSABLE',renewal_at=clock_timestamp()+interval '10 days',starts_at=clock_timestamp()-interval '1 minute',ends_at=clock_timestamp()+interval '6 days',balance_attested=1200,email_approved=true")
    def progress(self,n):
        self.arm();self.assertIsNotNone(self.ledger.claim())
        for step in range(1,n+1):
            cost=10 if step<4 else 1
            self.assertTrue(self.ledger.authorize_send(step,cost));self.assertTrue(self.ledger.settle(step,cost,True,"ENVELOPE_ACCEPTED"))
    def row(self):
        return dict(family="cleaning_brush",result_code="PRELIMINARY_DEMAND_REVIEW",asin="B000000001",months=12,signal_months=10,price_pence=1500,offer_count=3,cost_ceiling_pence=500)
    def test_disarmed(self):self.assertIsNone(self.ledger.claim());self.assertIsNone(self.ledger.email_claim())
    def test_concurrent_claim(self):
        self.arm()
        def claim(_):return Ledger(self.connect).claim()
        with ThreadPoolExecutor(max_workers=5) as pool:self.assertEqual(sum(r is not None for r in pool.map(claim,range(5))),1)
    def test_budget_and_finish(self):
        self.progress(4);self.assertTrue(self.ledger.finish([self.row()]));self.assertIsNone(Ledger(self.connect).claim())
    def test_empty(self):
        self.progress(3);self.assertFalse(self.ledger.finish([self.row()]));self.assertTrue(self.ledger.finish([]))
    def test_maximum_seven(self):
        self.arm()
        with self.owner() as c:
            c.execute("INSERT INTO stage5p.runs(day,state,claimed_at,deadline,finished_at) SELECT (clock_timestamp() AT TIME ZONE 'UTC')::date-x,'COMPLETE',clock_timestamp()-interval '1 day',clock_timestamp()-interval '23 hours',clock_timestamp()-interval '23 hours' FROM generate_series(1,7) x")
        self.assertIsNone(self.ledger.claim())
    def test_prior_expiry(self):
        self.arm()
        with self.owner() as c:c.execute("UPDATE stage5o.session SET evidence_until=clock_timestamp()+interval '1 hour'")
        self.assertIsNone(self.ledger.claim())
    def test_stale_purge(self):
        self.arm()
        with self.owner() as c:c.execute("UPDATE stage5n.session SET last_purge_at=clock_timestamp()-interval '40 minutes'")
        self.assertIsNone(self.ledger.claim())
    def test_unknown_halts(self):
        self.progress(1);self.assertTrue(self.ledger.authorize_send(2,10));self.assertTrue(self.ledger.settle(2,None,False,"RESPONSE_REJECTED"))
        self.assertFalse(self.ledger.authorize_send(3,10));self.assertIsNone(Ledger(self.connect).claim())
    def test_revocation_hides(self):
        self.progress(4);self.assertTrue(self.ledger.finish([self.row()]))
        with self.owner() as c:
            self.assertEqual(c.execute("SELECT count(*) FROM stage5p.private_evidence()").fetchone()[0],1)
            c.execute("UPDATE stage5p.policy SET approved=false")
            self.assertEqual(c.execute("SELECT count(*) FROM stage5p.private_evidence()").fetchone()[0],0)
        self.assertEqual(self.ledger.purge(),1)
    def test_permissions(self):
        with self.owner() as c:
            self.assertFalse(c.execute("SELECT has_table_privilege('monitor_reader','stage5p.evidence','SELECT')").fetchone()[0])
            self.assertFalse(c.execute("SELECT has_function_privilege('monitor_reader','stage5p.claim()','EXECUTE')").fetchone()[0])
            self.assertTrue(c.execute("SELECT has_function_privilege('monitor_reader','stage5p.dashboard()','EXECUTE')").fetchone()[0])
            self.assertFalse(c.execute("SELECT has_function_privilege('monitor_ingestion','stage5p.dashboard()','EXECUTE')").fetchone()[0])
    def test_email_claim_once(self):
        self.progress(3);self.assertTrue(self.ledger.finish([]))
        p=self.ledger.email_claim();self.assertEqual(p["state"],"COMPLETE")
        self.assertIsNone(self.ledger.email_claim())
        self.assertTrue(self.ledger.email_settle(p["day"],True))
        self.assertIsNone(self.ledger.email_claim())
    def test_email_unknown_stops(self):
        self.arm();p=self.ledger.email_claim();self.assertTrue(self.ledger.email_settle(p["day"],False))
        self.assertIsNone(self.ledger.email_claim())
    def test_no_extra_payload(self):
        self.progress(4);r=self.row();r["raw"]="private";self.assertFalse(self.ledger.finish([r]))
