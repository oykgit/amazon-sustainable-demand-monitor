import os
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from stage5k_live_discovery import DiscoveryLedger, RULES
DSN="postgresql://postgres:postgres@127.0.0.1:5432/stage5k_test"

@unittest.skipUnless(os.environ.get("STAGE5K_LOCAL_PG")=="1","disposable PostgreSQL required")
class SessionPostgres(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import psycopg
        cls.pg=psycopg
        with cls.pg.connect(DSN,autocommit=True) as conn:
            for role in ("monitor_ingestion","monitor_reader"):
                if not conn.execute("SELECT EXISTS(SELECT 1 FROM pg_roles WHERE rolname=%s)",(role,)).fetchone()[0]:
                    conn.execute("CREATE ROLE "+role+" NOLOGIN")
            for name in ("stage5d_commissioning.sql","stage5e_private_evidence.sql","stage5g_root_recovery.sql","stage5i_batch_verification.sql","stage5k_live_discovery.sql"):
                conn.execute(Path("sql",name).read_text())
    def owner(self):return self.pg.connect(DSN)
    def connect(self):
        c=self.owner();c.execute("SET ROLE monitor_ingestion");c.commit();return c
    def setUp(self):
        with self.owner() as c:
            c.execute("UPDATE stage5d.control SET state='BLOCKED',reserved=2,claimed_at=clock_timestamp(),finished_at=clock_timestamp(),first_actual=NULL,second_actual=NULL")
            c.execute("UPDATE stage5e.policy SET last_purge_at=clock_timestamp()")
            c.execute("UPDATE stage5g.root_recovery SET state='BLOCKED',reason='INVALID_ROOT_RESPONSE',actual=1,reserved=1,claimed_at=clock_timestamp()-interval '2 seconds',dispatched_at=clock_timestamp()-interval '1 second',finished_at=clock_timestamp()")
            c.execute("UPDATE stage5i.batch_verification SET state='BLOCKED',reason='MISSING_REQUESTED_CATEGORY',actual=1,reserved=1,claimed_at=clock_timestamp()-interval '2 seconds',dispatched_at=clock_timestamp()-interval '1 second',finished_at=clock_timestamp()")
            c.execute("DELETE FROM stage5k.evidence");c.execute("DELETE FROM stage5k.attempts")
            c.execute("UPDATE stage5k.session SET state='DISARMED',approved=false,prior_reviewed=false,cost_reviewed=false,terms_reference=NULL,renewal_at=NULL,expires_at=NULL,evidence_until=NULL,last_purge_at=NULL,balance_attested=NULL,reserved=0,dispatched=0,settled=0,claimed_at=NULL,finished_at=NULL,end_reason=NULL")
        self.ledger=DiscoveryLedger(self.connect)
    def arm(self):
        self.ledger.purge()
        with self.owner() as c:
            c.execute("UPDATE stage5k.session SET state='ARMED',approved=true,prior_reviewed=true,cost_reviewed=true,terms_reference='DISPOSABLE',renewal_at=clock_timestamp()+interval '10 days',expires_at=clock_timestamp()+interval '25 minutes',evidence_until=clock_timestamp()+interval '1 hour',balance_attested=6")
    def progress(self,n):
        self.arm();self.assertIsNotNone(self.ledger.claim())
        for step in range(1,n+1):
            self.assertTrue(self.ledger.authorize_send(step))
            self.assertTrue(self.ledger.settle(step,1,True,"ENVELOPE_ACCEPTED"))
    def rows(self,matches=True):
        return [{"family":f,"result_code":"STRUCTURAL_MATCH_REVIEW_ONLY" if matches else "NO_ELIGIBLE_SEARCH_MATCH",
                 "category_id":999100+i if matches else None,"parent_id":999200+i if matches else None} for i,f in enumerate(RULES)]
    def test_disarmed(self):self.assertIsNone(self.ledger.claim())
    def test_single_concurrent_claim_and_send(self):
        self.arm()
        with ThreadPoolExecutor(max_workers=5) as pool:
            self.assertEqual(sum(r is not None for r in pool.map(lambda _:self.ledger.claim(),range(5))),1)
            self.assertEqual(sum(pool.map(lambda _:self.ledger.authorize_send(1),range(5))),1)
        self.assertTrue(self.ledger.settle(1,1,True,"ENVELOPE_ACCEPTED"))
        self.assertFalse(self.ledger.authorize_send(1))
    def test_maximum_six(self):
        self.progress(6);self.assertFalse(self.ledger.authorize_send(7))
        self.assertTrue(self.ledger.finish(self.rows()))
        self.assertIsNone(self.ledger.claim())
    def test_no_batch_no_match(self):
        self.progress(5);self.assertTrue(self.ledger.finish(self.rows(False)))
    def test_no_evidence_before_lookup(self):
        self.progress(5);self.assertFalse(self.ledger.finish(self.rows()))
        self.assertTrue(self.ledger.finish(self.rows(False)))
    def test_no_early_finish(self):
        self.progress(4);self.assertFalse(self.ledger.finish(self.rows(False)))
    def test_no_step_skip(self):
        self.arm();self.ledger.claim();self.assertFalse(self.ledger.authorize_send(2))
    def test_no_settle_before_send(self):
        self.arm();self.ledger.claim();self.assertFalse(self.ledger.settle(1,1,True,"ENVELOPE_ACCEPTED"))
    def test_unsettled_dispatch_blocks_next(self):
        self.arm();self.ledger.claim();self.assertTrue(self.ledger.authorize_send(1))
        self.assertFalse(self.ledger.authorize_send(2));self.assertFalse(self.ledger.authorize_send(1));self.assertIsNone(self.ledger.claim())
    def test_bad_cost_or_reason(self):
        self.arm();self.ledger.claim();self.ledger.authorize_send(1)
        self.assertFalse(self.ledger.settle(1,2,True,"ENVELOPE_ACCEPTED"))
        self.assertFalse(self.ledger.settle(1,1,False,"secret"))
        self.assertTrue(self.ledger.settle(1,None,False,"HTTP_TOKENS_OR_RATE_LIMIT"))
        self.assertFalse(self.ledger.authorize_send(2))
        with self.owner() as c:self.assertEqual(c.execute("SELECT actual,reason FROM stage5k.attempts WHERE step=1").fetchone(),(None,"HTTP_TOKENS_OR_RATE_LIMIT"))
    def test_prior_not_settled(self):
        self.arm()
        with self.owner() as c:c.execute("UPDATE stage5i.batch_verification SET actual=NULL")
        self.assertIsNone(self.ledger.claim())
    def test_stale_purge_blocks(self):
        self.arm()
        with self.owner() as c:c.execute("UPDATE stage5k.session SET last_purge_at=clock_timestamp()-interval '31 minutes'")
        self.assertIsNone(self.ledger.claim())
    def test_gate_revoked_after_claim(self):
        self.arm();self.ledger.claim()
        with self.owner() as c:c.execute("UPDATE stage5k.session SET approved=false")
        self.assertFalse(self.ledger.authorize_send(1))
    def test_expired_evidence_hidden_and_purged(self):
        self.progress(6);self.assertTrue(self.ledger.finish(self.rows()))
        with self.owner() as c:
            self.assertEqual(c.execute("SELECT count(*) FROM stage5k.read_private_evidence()").fetchone()[0],5)
            c.execute("UPDATE stage5k.evidence SET collected_at=clock_timestamp()-interval '2 hours',expires_at=clock_timestamp()-interval '1 hour'")
            self.assertEqual(c.execute("SELECT count(*) FROM stage5k.read_private_evidence()").fetchone()[0],0)
        self.assertEqual(self.ledger.purge(),5)
    def test_revocation_hides_and_purges(self):
        self.progress(6);self.ledger.finish(self.rows())
        with self.owner() as c:
            c.execute("UPDATE stage5k.session SET approved=false")
            self.assertEqual(c.execute("SELECT count(*) FROM stage5k.read_private_evidence()").fetchone()[0],0)
        self.assertEqual(self.ledger.purge(),5)
    def test_extra_field_rejected(self):
        self.progress(6);rows=self.rows();rows[0]["raw"]="secret"
        self.assertFalse(self.ledger.finish(rows))
        with self.owner() as c:self.assertEqual(c.execute("SELECT count(*) FROM stage5k.evidence").fetchone()[0],0)
    def test_duplicate_family_atomic_rollback(self):
        self.progress(6);rows=self.rows();rows[1]["family"]=rows[0]["family"]
        with self.assertRaises(self.pg.errors.UniqueViolation):self.ledger.finish(rows)
        with self.owner() as c:
            self.assertEqual(c.execute("SELECT state FROM stage5k.session").fetchone()[0],"CLAIMED")
            self.assertEqual(c.execute("SELECT count(*) FROM stage5k.evidence").fetchone()[0],0)
    def test_permissions(self):
        with self.owner() as c:
            self.assertFalse(c.execute("SELECT has_table_privilege('monitor_ingestion','stage5k.evidence','SELECT,INSERT,UPDATE,DELETE')").fetchone()[0])
            self.assertFalse(c.execute("SELECT has_function_privilege('monitor_ingestion','stage5k.read_private_evidence()','EXECUTE')").fetchone()[0])
            self.assertFalse(c.execute("SELECT has_function_privilege('monitor_reader','stage5k.claim()','EXECUTE')").fetchone()[0])
    def test_renewal_margin(self):
        self.arm()
        with self.owner() as c:c.execute("UPDATE stage5k.session SET renewal_at=clock_timestamp()+interval '1 day'")
        self.assertIsNone(self.ledger.claim())
    def test_prior_records_preserved(self):
        with self.owner() as c:before=c.execute("SELECT * FROM stage5i.batch_verification").fetchone()
        self.progress(6);self.ledger.finish(self.rows())
        with self.owner() as c:after=c.execute("SELECT * FROM stage5i.batch_verification").fetchone()
        self.assertEqual(before,after)
    def test_unknown_dispatch_cost_preserved(self):
        self.progress(1);self.ledger.authorize_send(2);self.assertTrue(self.ledger.block("DISPATCH_UNCERTAIN"))
        with self.owner() as c:self.assertEqual(c.execute("SELECT actual,settled_at FROM stage5k.attempts WHERE step=2").fetchone(),(None,None))
        self.assertIsNone(self.ledger.claim())
if __name__=="__main__":unittest.main()
