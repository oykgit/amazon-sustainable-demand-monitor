"""Disposable local PostgreSQL only. Never uses production environment DSNs."""
import os
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from datetime import datetime,timezone
from expanded_campaign_storage import Ledger,read_dashboard
from expanded_campaign_reporting import email_report

@unittest.skipUnless(os.environ.get("EXPANDED_LOCAL_PG")=="1","disposable PostgreSQL required")
class ExpandedPostgres(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import psycopg
        cls.pg=psycopg
        cls.dsn="postgresql://postgres:postgres@127.0.0.1:5432/expanded_uk_test"
        with cls.pg.connect(cls.dsn,autocommit=True) as c:
            for role in ("monitor_ingestion","monitor_reader"):
                if not c.execute("SELECT EXISTS(SELECT 1 FROM pg_roles WHERE rolname=%s)",(role,)).fetchone()[0]:
                    c.execute("CREATE ROLE "+role+" NOLOGIN")
            for name in ("stage5d_commissioning.sql","stage5e_private_evidence.sql","stage5g_root_recovery.sql","stage5i_batch_verification.sql","stage5k_live_discovery.sql","stage5l_evidence_settlement.sql","stage5n_category_validation.sql","stage5o_product_discovery.sql","stage5p_operations.sql","expanded_uk_campaign.sql","expanded_uk_screening_audit.sql","expanded_commercial_source.sql","expanded_uk_indicative.sql","expanded_uk_supplier.sql","expanded_uk_puckator.sql"):
                c.execute(Path("sql",name).read_text())
    def owner(self):return self.pg.connect(self.dsn)
    def connect(self,role="monitor_ingestion"):
        c=self.owner();c.execute("SET ROLE "+role);c.commit();return c
    def setUp(self):
        now=datetime.now(timezone.utc)
        if now.hour==23 and now.minute>=29:self.skipTest("UTC boundary")
        with self.owner() as c:
            c.execute("TRUNCATE expanded_uk.evidence,expanded_uk.attempts,expanded_uk.runs,expanded_uk.outbox")
            c.execute("UPDATE expanded_uk.policy SET state='DISARMED',approved=false,cost_reviewed=false,prior_reviewed=false,terms_reference=NULL,renewal_at=NULL,starts_at=NULL,ends_at=NULL,balance_attested=NULL,email_approved=false,last_purge_at=NULL")
            c.execute("TRUNCATE stage5p.evidence,stage5p.attempts,stage5p.runs,stage5p.outbox")
            c.execute("INSERT INTO stage5p.runs(day,state,claimed_at,deadline,finished_at,dispatched,settled) SELECT (clock_timestamp() AT TIME ZONE 'UTC')::date-x,'COMPLETE',clock_timestamp()-interval '2 days',clock_timestamp()-interval '1 day',clock_timestamp()-interval '1 day',4,4 FROM generate_series(1,7) x")
            c.execute("INSERT INTO stage5p.attempts(day,step,planned,dispatched_at,settled_at,actual,accepted,reason) SELECT day,x,CASE WHEN x<4 THEN 10 ELSE 6 END,claimed_at,finished_at,CASE WHEN x<4 THEN 10 ELSE 6 END,true,'ENVELOPE_ACCEPTED' FROM stage5p.runs CROSS JOIN generate_series(1,4) x")
            for table in ("stage5e.policy","stage5k.session","stage5l.session","stage5n.session","stage5o.session","stage5p.policy"):
                c.execute("UPDATE "+table+" SET last_purge_at=clock_timestamp()")
        self.ledger=Ledger(self.connect)
    def arm(self):
        self.ledger.purge()
        with self.owner() as c:
            c.execute("""UPDATE expanded_uk.policy SET state='ARMED',approved=true,cost_reviewed=true,prior_reviewed=true,terms_reference='DISPOSABLE',renewal_at=clock_timestamp()+interval '10 days',starts_at=date_trunc('day',clock_timestamp() AT TIME ZONE 'UTC') AT TIME ZONE 'UTC',ends_at=(date_trunc('day',clock_timestamp() AT TIME ZONE 'UTC') AT TIME ZONE 'UTC')+interval '168 hours',balance_attested=1200,email_approved=true""")
    def progress(self,costs):
        self.arm();self.assertIsNotNone(self.ledger.claim())
        for step,cost in enumerate(costs,1):
            self.assertTrue(self.ledger.authorize_send(step,cost))
            self.assertTrue(self.ledger.settle(step,cost,True))
    def row(self,family="cleaning_brush"):
        return dict(family=family,result_code="FAMILY_HOLD",asin=None,months=None,signal_months=None,price_pence=None,offer_count=None,cost_ceiling_pence=None)
    def test_disarmed(self):
        self.assertIsNone(self.ledger.claim())
        self.assertIsNone(self.ledger.email_claim())
    def test_concurrent_claim(self):
        self.arm()
        with ThreadPoolExecutor(max_workers=5) as pool:
            self.assertEqual(sum(r is not None for r in pool.map(lambda _:Ledger(self.connect).claim(),range(5))),1)
    def test_daily_bound_and_family(self):
        self.progress([10]*7+[6]*11+[4])
        self.assertFalse(self.ledger.authorize_send(20,1))
        self.assertFalse(self.ledger.finish([self.row()]*70))
        import broad_discovery_plan as p
        rows=[self.row(f.key) for f in p.families(1) for _ in range(10)]
        self.assertTrue(self.ledger.finish(rows))
        self.assertIsNone(Ledger(self.connect).claim())
        data=read_dashboard(lambda:self.connect("monitor_reader"))
        self.assertEqual(data["known_tokens"],140)
        self.assertEqual(len(data["evidence"]),70)
        self.assertEqual(len(data["search_coverage"]),7)
        payload=self.ledger.email_claim()
        self.assertIn("Accepted family searches: 7/7",email_report(payload)[1])
        self.assertTrue(self.ledger.email_settle(payload["day"],True))
        self.assertIsNone(self.ledger.email_claim())
    def test_uncertain_halts(self):
        self.progress([10])
        self.assertTrue(self.ledger.authorize_send(2,10))
        self.assertTrue(self.ledger.settle(2,None,False))
        self.assertFalse(self.ledger.authorize_send(3,10))
        self.assertIsNone(Ledger(self.connect).claim())
    def test_stale_purge(self):
        self.arm()
        with self.owner() as c:c.execute("UPDATE stage5p.policy SET last_purge_at=clock_timestamp()-interval '2 hours'")
        self.assertIsNone(self.ledger.claim())
    def test_revoke_and_purge(self):
        self.progress([10]*7+[1]);self.assertTrue(self.ledger.finish([self.row()]))
        with self.owner() as c:c.execute("UPDATE expanded_uk.policy SET approved=false")
        self.assertEqual(read_dashboard(lambda:self.connect("monitor_reader"))["evidence"],[])
        self.assertEqual(self.ledger.purge(),1)
    def test_audit_wrapper_and_no_repeat(self):
        self.progress([10]*7+[1]);self.assertTrue(self.ledger.finish([self.row()]))
        payload=self.ledger.email_claim()
        if 'rejection_counts' not in payload:
            self.fail("audit migration not installed")
        self.assertEqual(payload["rejection_counts"],{"FAMILY_HOLD":1})
        self.assertIn("Product did not match research family: 1",email_report(payload)[1])
        self.assertIsNone(self.ledger.email_claim())

    def test_audit_expired_or_revoked(self):
        self.progress([10]*7+[1]);self.assertTrue(self.ledger.finish([self.row()]))
        with self.owner() as c:
            c.execute("UPDATE expanded_uk.runs SET evidence_until=clock_timestamp()-interval '1 second'")
        payload=self.ledger.email_claim()
        self.assertEqual(payload["rejection_counts"],{})
        self.assertEqual(payload["screened"],0)

    def test_indicative_atomic_retention_and_permissions(self):
        self.progress([10]*7+[2])
        base=dict(family="cleaning_brush",result_code="PRELIMINARY_DEMAND_REVIEW",asin="B000000001",
            months=12,signal_months=12,price_pence=1500,offer_count=2,cost_ceiling_pence=500)
        held=dict(self.row(),result_code="VARIANT_OR_REDIRECT_HOLD")
        fee=dict(status="INDICATIVE_FEE_SCENARIO",sale_pence=1500,current_price_pence=1500,
            referral_pence=225,fulfilment_pence=250,vat_scenario_pence=250,
            extra_reserve_pence=200,target_contribution_pence=300,max_landed_pence=275)
        self.assertFalse(self.ledger.finish_with_previews([base,held],[dict(fee,max_landed_pence=999),{"status":"VARIANT_HISTORY_REVIEW_READY"}]))
        self.assertTrue(self.ledger.finish_with_previews([base,held],[fee,{"status":"VARIANT_HISTORY_REVIEW_READY"}]))
        data=read_dashboard(lambda:self.connect("monitor_reader"))
        self.assertEqual(len(data["evidence"]),2)
        self.assertEqual(next(r for r in data["evidence"] if r["asin"])["commercial_preview"],fee)
        self.assertIsNone(next(r for r in data["evidence"] if not r["asin"])["asin"])
        with self.owner() as c:
            self.assertFalse(c.execute("SELECT has_function_privilege('monitor_reader','expanded_uk.finish_with_previews(date,jsonb,jsonb)','EXECUTE')").fetchone()[0])
            c.execute("UPDATE expanded_uk.policy SET approved=false")
        self.assertEqual(read_dashboard(lambda:self.connect("monitor_reader"))["evidence"],[])
        self.assertEqual(self.ledger.purge(),2)

    def test_supplier_preview_atomic_permissions_and_retention(self):
        self.progress([10]*7+[1])
        base=dict(family="cleaning_brush",result_code="PRELIMINARY_DEMAND_REVIEW",asin="B000000001",
            months=12,signal_months=12,price_pence=1500,offer_count=2,cost_ceiling_pence=500)
        fee=dict(status="INDICATIVE_FEE_SCENARIO",sale_pence=1500,current_price_pence=1500,
            referral_pence=225,fulfilment_pence=250,vat_scenario_pence=250,
            extra_reserve_pence=200,target_contribution_pence=300,max_landed_pence=275)
        from expanded_supplier_matching import match
        preview=match("TEST",fee,{"TEST":[("TEST-1",125,100,5,"ONE_UNVERIFIED")]})
        self.assertFalse(self.ledger.finish_with_supplier([base],[fee],[dict(preview,net_pence=9999)]))
        self.assertTrue(self.ledger.finish_with_supplier([base],[fee],[preview]))
        data=read_dashboard(lambda:self.connect("monitor_reader"))
        self.assertEqual(data["evidence"][0]["supplier_preview"],preview)
        with self.owner() as c:
            self.assertFalse(c.execute("SELECT has_function_privilege('monitor_reader','expanded_uk.finish_with_supplier(date,jsonb,jsonb,jsonb)','EXECUTE')").fetchone()[0])
            c.execute("UPDATE expanded_uk.policy SET approved=false")
        self.assertEqual(read_dashboard(lambda:self.connect("monitor_reader"))["evidence"],[])
        self.assertEqual(self.ledger.purge(),1)

    def test_puckator_preview_atomic_permissions_retention(self):
        self.progress([10]*7+[1])
        base=dict(family="cleaning_brush",result_code="PRELIMINARY_DEMAND_REVIEW",asin="B000000001",
            months=12,signal_months=12,price_pence=1500,offer_count=2,cost_ceiling_pence=500)
        fee=dict(status="INDICATIVE_FEE_SCENARIO",sale_pence=1500,current_price_pence=1500,
            referral_pence=225,fulfilment_pence=250,vat_scenario_pence=250,
            extra_reserve_pence=200,target_contribution_pence=300,max_landed_pence=275)
        supplier={"status":"NO_EXACT_CATALOGUE_MATCH"}
        puckator={"status":"EXACT_GTIN_CATALOGUE_LEAD","supplier_item":"P1","price_pence":250,"stock":100,"order_increment":5}
        self.assertTrue(self.ledger.multi_supplier_ready())
        self.assertFalse(self.ledger.finish_with_multi_supplier([base],[fee],[supplier],[dict(puckator,order_increment=101)]))
        self.assertTrue(self.ledger.finish_with_multi_supplier([base],[fee],[supplier],[puckator]))
        data=read_dashboard(lambda:self.connect("monitor_reader"))
        self.assertEqual(data["evidence"][0]["puckator_preview"],puckator)
        with self.owner() as c:
            self.assertFalse(c.execute("SELECT has_function_privilege('monitor_reader','expanded_uk.finish_with_multi_supplier(date,jsonb,jsonb,jsonb,jsonb)','EXECUTE')").fetchone()[0])
            c.execute("UPDATE expanded_uk.policy SET approved=false")
        self.assertEqual(read_dashboard(lambda:self.connect("monitor_reader"))["evidence"],[])
        self.assertEqual(self.ledger.purge(),1)

    def test_permissions(self):
        with self.owner() as c:
            self.assertFalse(c.execute("SELECT has_table_privilege('monitor_reader','expanded_uk.evidence','SELECT')").fetchone()[0])
            self.assertFalse(c.execute("SELECT has_function_privilege('monitor_reader','expanded_uk.claim()','EXECUTE')").fetchone()[0])
            self.assertTrue(c.execute("SELECT has_function_privilege('monitor_reader','expanded_uk.dashboard()','EXECUTE')").fetchone()[0])

            self.assertFalse(c.execute("SELECT has_function_privilege('monitor_reader','expanded_uk.email_claim_with_audit()','EXECUTE')").fetchone()[0])
            self.assertTrue(c.execute("SELECT has_function_privilege('monitor_ingestion','expanded_uk.email_claim_with_audit()','EXECUTE')").fetchone()[0])

    def test_commercial_source_disarmed_and_permitted_session(self):
        from expanded_commercial_source_operations import SourceLedger
        from datetime import timedelta
        src=SourceLedger(self.connect)
        self.assertIsNone(src.candidate())
        self.progress([10]*7+[1])
        entry=dict(family="cleaning_brush",result_code="PRELIMINARY_DEMAND_REVIEW",asin="B000000001",
            months=12,signal_months=12,price_pence=1000,offer_count=2,cost_ceiling_pence=300)
        self.assertTrue(self.ledger.finish([entry]))
        with self.owner() as c:
            c.execute("UPDATE expanded_commercial_source.control SET approved=true,state='ARMED',terms_reference='DISPOSABLE',authorized_until=clock_timestamp()+interval '1 hour',dispatched=0,settled=0,result=NULL,candidate_id=NULL,expires_at=NULL")
        self.assertIsNone(src.candidate())
        self.assertEqual(src.purge(),0)
        candidate=src.candidate();self.assertEqual(candidate["asin"],entry["asin"])
        deadline=datetime.now(timezone.utc)+timedelta(minutes=5)
        self.assertTrue(src.claim(entry["asin"],deadline,7))
        self.assertFalse(src.claim(entry["asin"],deadline,7))
        self.assertFalse(src.permit("offers"))
        for op in ("amazon_oauth","catalog","offers","restrictions","fees"):
            self.assertTrue(src.permit(op));self.assertFalse(src.permit(op))
            self.assertTrue(src.settle(op,True))
        self.assertTrue(src.finish(dict(offer_rows=2,seller_count=2,restrictions=0,fee_estimate_pence=300,retail_lead_count=None,retail_minimum_pence=None)))
        view=SourceLedger(lambda:self.connect("monitor_reader")).preview()
        self.assertEqual(view["source_summary"]["fee_estimate_pence"],300)
        self.assertFalse(src.permit("ebay_oauth"))
        with self.owner() as c:
            c.execute("UPDATE expanded_commercial_source.control SET approved=false")
        self.assertIsNone(SourceLedger(lambda:self.connect("monitor_reader")).preview()["source_summary"])
        self.assertEqual(src.purge(),1)
        with self.owner() as c:
            c.execute("UPDATE expanded_commercial_source.control SET state='DISARMED',approved=false,terms_reference=NULL,authorized_until=NULL,dispatched=0,settled=0,last_purge_at=NULL,deadline=NULL")
