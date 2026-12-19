import os
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from stage5n_category_validation import ValidationLedger as DiscoveryLedger, TERMS
DSN="postgresql://postgres:postgres@127.0.0.1:5432/stage5n_test"

@unittest.skipUnless(os.environ.get("STAGE5N_LOCAL_PG")=="1","disposable PostgreSQL required")
class SessionPostgres(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import psycopg
        cls.pg=psycopg
        with cls.pg.connect(DSN,autocommit=True) as conn:
            for role in ("monitor_ingestion","monitor_reader"):
                if not conn.execute("SELECT EXISTS(SELECT 1 FROM pg_roles WHERE rolname=%s)",(role,)).fetchone()[0]:
                    conn.execute("CREATE ROLE "+role+" NOLOGIN")
            for name in ("stage5d_commissioning.sql","stage5e_private_evidence.sql","stage5g_root_recovery.sql","stage5i_batch_verification.sql","stage5k_live_discovery.sql","stage5l_evidence_settlement.sql","stage5n_category_validation.sql"):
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
            c.execute("UPDATE stage5k.session SET state='BLOCKED',approved=true,reserved=6,dispatched=6,settled=6,claimed_at=clock_timestamp()-interval '1 minute',finished_at=clock_timestamp(),end_reason='EVIDENCE_SETTLEMENT_UNCONFIRMED',last_purge_at=clock_timestamp()")
            c.execute("INSERT INTO stage5k.attempts(step,dispatched_at,settled_at,actual,accepted,reason) SELECT x,clock_timestamp()-interval '30 seconds',clock_timestamp()-interval '20 seconds',1,true,'ENVELOPE_ACCEPTED' FROM generate_series(1,6) x")
            c.execute("DELETE FROM stage5l.evidence");c.execute("DELETE FROM stage5l.attempts")
            c.execute("UPDATE stage5l.session SET state='COMPLETE',approved=true,reserved=6,dispatched=6,settled=6,claimed_at=clock_timestamp()-interval '2 hours',finished_at=clock_timestamp()-interval '119 minutes',expires_at=clock_timestamp()-interval '110 minutes',evidence_until=clock_timestamp()-interval '1 hour',end_reason='FINISHED_REVIEW_REQUIRED',last_purge_at=clock_timestamp()")
            c.execute("INSERT INTO stage5l.attempts(step,dispatched_at,settled_at,actual,accepted,reason) SELECT x,clock_timestamp()-interval '119 minutes 50 seconds',clock_timestamp()-interval '119 minutes 40 seconds',1,true,'ENVELOPE_ACCEPTED' FROM generate_series(1,6) x")
            c.execute("DELETE FROM stage5n.evidence");c.execute("DELETE FROM stage5n.attempts")
            c.execute("UPDATE stage5n.session SET state='DISARMED',approved=false,prior_reviewed=false,cost_reviewed=false,terms_reference=NULL,renewal_at=NULL,expires_at=NULL,evidence_until=NULL,last_purge_at=NULL,balance_attested=NULL,reserved=0,dispatched=0,settled=0,claimed_at=NULL,finished_at=NULL,end_reason=NULL")
        self.ledger=DiscoveryLedger(self.connect)
    def arm(self):
        self.ledger.purge()
        with self.owner() as c:
            c.execute("UPDATE stage5n.session SET state='ARMED',approved=true,prior_reviewed=true,cost_reviewed=true,terms_reference='DISPOSABLE',renewal_at=clock_timestamp()+interval '10 days',expires_at=clock_timestamp()+interval '12 minutes',evidence_until=clock_timestamp()+interval '1 hour',balance_attested=4")
    def progress(self,n):
        self.arm();self.assertIsNotNone(self.ledger.claim())
        for step in range(1,n+1):
            self.assertTrue(self.ledger.authorize_send(step))
            self.assertTrue(self.ledger.settle(step,1,True,"ENVELOPE_ACCEPTED"))
    def rows(self,matches=True):
        return [{"family":f,"result_code":"STRUCTURAL_MATCH_REVIEW_ONLY" if matches else "NO_ELIGIBLE_SEARCH_MATCH",
                 "category_id":999100+i if matches else None,"parent_id":999200+i if matches else None} for i,f in enumerate(TERMS)]
    def test_disarmed(self):self.assertIsNone(self.ledger.claim())
    def test_single_concurrent_claim_and_send(self):
        self.arm()
        with ThreadPoolExecutor(max_workers=5) as pool:
            self.assertEqual(sum(r is not None for r in pool.map(lambda _:self.ledger.claim(),range(5))),1)
            self.assertEqual(sum(pool.map(lambda _:self.ledger.authorize_send(1),range(5))),1)
        self.assertTrue(self.ledger.settle(1,1,True,"ENVELOPE_ACCEPTED"))
        self.assertFalse(self.ledger.authorize_send(1))
    def test_maximum_four(self):
        self.progress(4);self.assertFalse(self.ledger.authorize_send(5))
        self.assertTrue(self.ledger.finish(self.rows()))
        self.assertIsNone(self.ledger.claim())
    def test_no_batch_no_match(self):
        self.progress(3);self.assertTrue(self.ledger.finish(self.rows(False)))
    def test_no_evidence_before_lookup(self):
        self.progress(3);self.assertFalse(self.ledger.finish(self.rows()))
        self.assertTrue(self.ledger.finish(self.rows(False)))
    def test_no_early_finish(self):
        self.progress(2);self.assertFalse(self.ledger.finish(self.rows(False)))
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
        with self.owner() as c:self.assertEqual(c.execute("SELECT actual,reason FROM stage5n.attempts WHERE step=1").fetchone(),(None,"HTTP_TOKENS_OR_RATE_LIMIT"))
    def test_prior_not_settled(self):
        self.arm()
        with self.owner() as c:c.execute("UPDATE stage5i.batch_verification SET actual=NULL")
        self.assertIsNone(self.ledger.claim())
    def test_stale_purge_blocks(self):
        self.arm()
        with self.owner() as c:c.execute("UPDATE stage5n.session SET last_purge_at=clock_timestamp()-interval '31 minutes'")
        self.assertIsNone(self.ledger.claim())
    def test_gate_revoked_after_claim(self):
        self.arm();self.ledger.claim()
        with self.owner() as c:c.execute("UPDATE stage5n.session SET approved=false")
        self.assertFalse(self.ledger.authorize_send(1))
    def test_expired_evidence_hidden_and_purged(self):
        self.progress(4);self.assertTrue(self.ledger.finish(self.rows()))
        with self.owner() as c:
            self.assertEqual(c.execute("SELECT count(*) FROM stage5n.read_private_evidence()").fetchone()[0],3)
            c.execute("UPDATE stage5n.evidence SET collected_at=clock_timestamp()-interval '2 hours',expires_at=clock_timestamp()-interval '1 hour'")
            self.assertEqual(c.execute("SELECT count(*) FROM stage5n.read_private_evidence()").fetchone()[0],0)
        self.assertEqual(self.ledger.purge(),3)
    def test_revocation_hides_and_purges(self):
        self.progress(4);self.ledger.finish(self.rows())
        with self.owner() as c:
            c.execute("UPDATE stage5n.session SET approved=false")
            self.assertEqual(c.execute("SELECT count(*) FROM stage5n.read_private_evidence()").fetchone()[0],0)
        self.assertEqual(self.ledger.purge(),3)
    def test_extra_field_rejected(self):
        self.progress(4);rows=self.rows();rows[0]["raw"]="secret"
        self.assertFalse(self.ledger.finish(rows))
        with self.owner() as c:self.assertEqual(c.execute("SELECT count(*) FROM stage5n.evidence").fetchone()[0],0)
    def test_duplicate_family_atomic_rollback(self):
        self.progress(4);rows=self.rows();rows[1]["family"]=rows[0]["family"]
        with self.assertRaises(self.pg.errors.UniqueViolation):self.ledger.finish(rows)
        with self.owner() as c:
            self.assertEqual(c.execute("SELECT state FROM stage5n.session").fetchone()[0],"CLAIMED")
            self.assertEqual(c.execute("SELECT count(*) FROM stage5n.evidence").fetchone()[0],0)
    def test_permissions(self):
        with self.owner() as c:
            self.assertFalse(c.execute("SELECT has_table_privilege('monitor_ingestion','stage5n.evidence','SELECT,INSERT,UPDATE,DELETE')").fetchone()[0])
            self.assertFalse(c.execute("SELECT has_function_privilege('monitor_ingestion','stage5n.read_private_evidence()','EXECUTE')").fetchone()[0])
            self.assertFalse(c.execute("SELECT has_function_privilege('monitor_reader','stage5n.claim()','EXECUTE')").fetchone()[0])
    def test_renewal_margin(self):
        self.arm()
        with self.owner() as c:c.execute("UPDATE stage5n.session SET renewal_at=clock_timestamp()+interval '1 day'")
        self.assertIsNone(self.ledger.claim())
    def test_prior_records_preserved(self):
        with self.owner() as c:before=c.execute("SELECT * FROM stage5i.batch_verification").fetchone()
        self.progress(4);self.ledger.finish(self.rows())
        with self.owner() as c:after=c.execute("SELECT * FROM stage5i.batch_verification").fetchone()
        self.assertEqual(before,after)
    def test_unknown_dispatch_cost_preserved(self):
        self.progress(1);self.ledger.authorize_send(2);self.assertTrue(self.ledger.block("DISPATCH_UNCERTAIN"))
        with self.owner() as c:self.assertEqual(c.execute("SELECT actual,settled_at FROM stage5n.attempts WHERE step=2").fetchone(),(None,None))
        self.assertIsNone(self.ledger.claim())
    def test_exact_5k_timing_regression(self):
        self.arm()
        # Previously fresh at start, but insufficient coverage before final settlement.
        with self.owner() as c:
            c.execute("UPDATE stage5e.policy SET last_purge_at=clock_timestamp()-interval '29 minutes 30 seconds'")
        self.assertIsNone(self.ledger.claim())
        with self.owner() as c:self.assertEqual(c.execute("SELECT dispatched FROM stage5n.session").fetchone()[0],0)
    def test_purge_coverage_all_four(self):
        for table in ("stage5e.policy","stage5k.session","stage5l.session","stage5n.session"):
            self.arm()
            with self.owner() as c:c.execute("UPDATE "+table+" SET last_purge_at=clock_timestamp()-interval '20 minutes'")
            self.assertIsNone(self.ledger.claim())
            with self.owner() as c:c.execute("UPDATE "+table+" SET last_purge_at=clock_timestamp()")
    def test_short_claim_window(self):
        self.arm()
        with self.owner() as c:c.execute("UPDATE stage5n.session SET expires_at=clock_timestamp()+interval '4 minutes'")
        self.assertIsNone(self.ledger.claim())
    def test_claim_deadline_reserves_finalization(self):
        self.arm();deadline=self.ledger.claim()
        with self.owner() as c:
            expiry=c.execute("SELECT expires_at FROM stage5n.session").fetchone()[0]
        self.assertEqual((expiry-deadline).total_seconds(),60)
    def test_last_dispatch_margin(self):
        self.arm();self.assertIsNotNone(self.ledger.claim())
        with self.owner() as c:c.execute("UPDATE stage5n.session SET expires_at=clock_timestamp()+interval '85 seconds'")
        self.assertFalse(self.ledger.authorize_send(1))
    def test_prior_5k_exact_accounting_required(self):
        self.arm()
        with self.owner() as c:c.execute("UPDATE stage5k.attempts SET actual=0 WHERE step=6")
        self.assertIsNone(self.ledger.claim())
    def test_no_prior_attempt_reset(self):
        with self.owner() as c:
            before=c.execute("SELECT * FROM stage5k.session").fetchone()
            rows=c.execute("SELECT * FROM stage5k.attempts ORDER BY step").fetchall()
        self.progress(4);self.assertTrue(self.ledger.finish(self.rows()))
        with self.owner() as c:
            self.assertEqual(before,c.execute("SELECT * FROM stage5k.session").fetchone())
            self.assertEqual(rows,c.execute("SELECT * FROM stage5k.attempts ORDER BY step").fetchall())
    def test_expired_after_last_settlement_cannot_finish(self):
        self.progress(4)
        with self.owner() as c:c.execute("UPDATE stage5n.session SET expires_at=clock_timestamp()-interval '1 second'")
        self.assertFalse(self.ledger.finish(self.rows()))
    def test_purge_revoked_after_dispatch_blocks_finish(self):
        self.progress(4)
        with self.owner() as c:c.execute("UPDATE stage5e.policy SET last_purge_at=clock_timestamp()-interval '31 minutes'")
        self.assertFalse(self.ledger.finish(self.rows()))
    def test_prior_l_exact_accounting_required(self):
        self.arm()
        with self.owner() as c:c.execute("UPDATE stage5l.attempts SET actual=0 WHERE step=6")
        self.assertIsNone(self.ledger.claim())
    def test_prior_l_not_complete_blocks(self):
        self.arm()
        with self.owner() as c:c.execute("UPDATE stage5l.session SET state='BLOCKED'")
        self.assertIsNone(self.ledger.claim())
    def test_prior_evidence_expired_but_not_deleted_blocks(self):
        self.arm()
        with self.owner() as c:
            c.execute("INSERT INTO stage5l.evidence(family,result_code,collected_at,expires_at) VALUES('cleaning_brush','NO_ELIGIBLE_SEARCH_MATCH',clock_timestamp()-interval '2 hours',clock_timestamp()-interval '1 hour')")
            self.assertEqual(c.execute("SELECT count(*) FROM stage5l.read_private_evidence()").fetchone()[0],0)
        self.assertIsNone(self.ledger.claim())
    def test_prior_expiry_not_elapsed_blocks(self):
        self.arm()
        with self.owner() as c:c.execute("UPDATE stage5l.session SET evidence_until=clock_timestamp()+interval '1 minute'")
        self.assertIsNone(self.ledger.claim())
    def test_prior_purge_must_be_after_expiry(self):
        self.arm()
        with self.owner() as c:
            c.execute("UPDATE stage5l.session SET last_purge_at=clock_timestamp()-interval '2 minutes',evidence_until=clock_timestamp()-interval '1 minute'")
        self.assertIsNone(self.ledger.claim())
    def test_prior_l_preserved(self):
        with self.owner() as c:
            before=c.execute("SELECT * FROM stage5l.session").fetchone()
            rows=c.execute("SELECT * FROM stage5l.attempts ORDER BY step").fetchall()
        self.progress(4);self.assertTrue(self.ledger.finish(self.rows()))
        with self.owner() as c:
            self.assertEqual(before,c.execute("SELECT * FROM stage5l.session").fetchone())
            self.assertEqual(rows,c.execute("SELECT * FROM stage5l.attempts ORDER BY step").fetchall())
    def test_out_of_scope_family_rejected_atomically(self):
        self.progress(4);rows=self.rows();rows[0]["family"]="nonfood_storage_box"
        with self.assertRaises(self.pg.errors.CheckViolation):self.ledger.finish(rows)
        with self.owner() as c:self.assertEqual(c.execute("SELECT count(*) FROM stage5n.evidence").fetchone()[0],0)
    def test_batch_capacity_hold_is_storable(self):
        self.progress(4);rows=self.rows(False);rows[0]["result_code"]="BATCH_CAPACITY_REVIEW"
        self.assertTrue(self.ledger.finish(rows))
    def test_finish_accounting_tampering_blocks(self):
        self.progress(4)
        with self.owner() as c:c.execute("UPDATE stage5n.attempts SET accepted=false WHERE step=4")
        self.assertFalse(self.ledger.finish(self.rows()))
if __name__=="__main__":unittest.main()
