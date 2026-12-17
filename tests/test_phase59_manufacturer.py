import copy
from decimal import Decimal as D
import unittest
from phase50e_supplier import GATES
from phase55_competitor_gap import demo_inputs,NOW,START,END
from phase57_branding import build_brief
from phase58_economics import assess,demo_scenario
from phase59_manufacturer import match,demo,demo_directory,digest

class ManufacturerTests(unittest.TestCase):
    def setUp(self):
        self.products,self.rows=demo_inputs()
        self.scenario=demo_scenario(build_brief(self.products,self.rows,NOW,START,END))
        self.e=assess(self.products,self.rows,NOW,START,END,self.scenario)
        self.directory=demo_directory(self.e)
    def report(self):
        return match(self.products,self.rows,NOW,START,END,self.scenario,self.directory)
    def supplier(self,n=0): return self.directory["suppliers"][n]
    def row(self,n=0): return self.report()["suppliers"][n]
    def quote(self,n=0,c=0): return self.supplier(n)["quotes"][c]
    def qout(self,n=0,c=0): return self.row(n)["quotes"][c]
    def refresh(self):
        self.e=assess(self.products,self.rows,NOW,START,END,self.scenario)
        self.directory["economics_sha256"]=digest(self.e)
    def test_demo(self):
        self.assertEqual(demo()["status"],"OFFLINE_MANUFACTURER_MATCHING_READY")
    def test_three_distinct_outcomes(self):
        self.assertEqual([x["status"] for x in self.report()["suppliers"]],["SYNTHETIC_ECONOMICS_BLOCKED","PENDING_EVIDENCE","REJECTED"])
    def test_legacy_reused(self):
        self.assertEqual(self.report()["legacy_sourcing_gates"],list(GATES))
        self.assertTrue(set(GATES)<=set(x["gate"] for x in self.row()["gates"]))
    def test_economics_fingerprint(self):
        self.assertEqual(self.report()["phase58_report_sha256"],digest(self.e))
    def test_directory_fingerprint(self):
        self.assertEqual(self.report()["directory_sha256"],digest(self.directory))
    def test_source_authorization(self):
        self.directory["source"]="UNAUTHORIZED_DIRECTORY"
        self.assertRaises(ValueError,self.report)
    def test_live_directory(self):
        self.directory["evidence_kind"]="LIVE"
        self.assertRaises(ValueError,self.report)
    def test_live_supplier(self):
        self.supplier()["evidence_kind"]="LIVE"
        self.assertRaises(ValueError,self.report)
    def test_live_quote(self):
        self.quote()["evidence_kind"]="LIVE"
        self.assertRaises(ValueError,self.report)
    def test_fake_economics_hash(self):
        self.directory["economics_sha256"]="0"*64
        self.assertRaises(ValueError,self.report)
    def test_scope_mismatch(self):
        self.quote()["proposal_ids"]=[]
        self.assertRaises(ValueError,self.report)
    def test_supplier_scope_mismatch(self):
        self.supplier()["proposal_ids"]=[]
        self.assertRaises(ValueError,self.report)
    def test_bad_gate_source(self):
        self.supplier()["gates"]["identity"]["source_ref"]="https://example.com"
        self.assertRaises(ValueError,self.report)
    def test_gate_scope_mismatch(self):
        self.supplier()["gates"]["identity"]["supplier_id"]="SIM-MFR-B"
        self.assertRaises(ValueError,self.report)
    def test_wrong_gate_evidence_kind(self):
        self.supplier()["gates"]["identity"]["kind"]="QUOTE_RECORD"
        self.assertRaises(ValueError,self.report)
    def test_missing_sample(self):
        self.assertIn("sample_inspection",self.row(1)["missing"])
        self.assertIsNone(self.qout(1)["financial"])
    def test_missing_ip(self):
        self.assertIn("ip_clearance",self.row(1)["missing"])
    def test_missing_identity(self):
        self.supplier()["legal_name"]=None
        self.assertIn("legal_identity_fields",self.row()["missing"])
    def test_failed_safety(self):
        self.supplier()["gates"]["product_safety"]["value"]=False
        self.assertEqual(self.row()["status"],"REJECTED")
    def test_expired_gate(self):
        self.supplier()["gates"]["identity"]["expires_at"]="2026-12-16T00:00:00Z"
        self.assertIn("identity",self.row()["missing"])
    def test_stale_failed_gate(self):
        self.supplier()["gates"]["product_safety"]["value"]=False
        self.supplier()["gates"]["product_safety"]["expires_at"]="2026-12-16T00:00:00Z"
        self.assertEqual(self.row()["status"],"REJECTED")
    def test_future_gate(self):
        self.supplier()["gates"]["identity"]["observed_at"]="2026-12-17T00:00:00Z"
        self.assertRaises(ValueError,self.report)
    def test_gate_invalid_bool(self):
        self.supplier()["gates"]["identity"]["value"]="true"
        self.assertRaises(ValueError,self.report)
    def test_per_proposal_capability(self):
        cap=self.row()["capabilities"][0]
        self.assertEqual(cap["status"],"MET_SYNTHETIC")
        self.assertEqual(cap["proposal_id"],self.e["source_proposals"][0]["proposal_id"])
        self.assertEqual(cap["evidence_digest"],digest(cap["record"]))
    def test_capability_missing(self):
        self.supplier()["capabilities"]=[]
        self.assertEqual(self.row()["status"],"PENDING_EVIDENCE")
    def test_capability_failed(self):
        self.supplier()["capabilities"][0]["status"]=False
        self.assertEqual(self.row()["status"],"REJECTED")
    def test_capability_material_unknown(self):
        self.supplier()["capabilities"][0]["material_scope"]=None
        self.assertEqual(self.row()["status"],"PENDING_EVIDENCE")
    def test_capability_scope_mismatch(self):
        self.supplier()["capabilities"][0]["proposal_id"]="fake"
        self.assertRaises(ValueError,self.report)
    def test_quote_expiry(self):
        self.quote()["valid_until"]="2026-12-16T00:00:00Z"
        self.assertIn("fresh_quote",self.qout()["missing"])
        self.assertIsNone(self.qout()["financial"])
    def test_quote_age(self):
        self.quote()["issued_at"]="2026-12-08T00:00:00Z"
        self.assertEqual(self.qout()["freshness"],"STALE")
    def test_future_quote(self):
        self.quote()["issued_at"]="2026-12-17T00:00:00Z"
        self.assertRaises(ValueError,self.report)
    def test_invalid_quote_dates(self):
        self.quote()["valid_until"]="2026-12-14T00:00:00Z"
        self.assertRaises(ValueError,self.report)
    def test_quote_missing_cost(self):
        self.quote()["landed_unit_costs_eur"]["product_eur"]=None
        self.assertEqual(self.qout()["status"],"PENDING_EVIDENCE")
    def test_quote_missing_lead_time(self):
        self.quote()["lead_days"]=None
        self.assertIn("lead_days",self.qout()["missing"])
    def test_quote_missing_payment(self):
        self.quote()["payment_terms"]=None
        self.assertIn("payment_terms",self.qout()["missing"])
    def test_wrong_currency(self):
        self.quote()["currency"]="GBP"
        self.assertRaises(ValueError,self.report)
    def test_moq(self):
        self.quote()["moq"]=41
        self.assertIn("QUANTITY_BELOW_MOQ",self.qout()["failures"])
    def test_pack_multiple(self):
        self.quote()["pack_multiple"]=3
        self.assertIn("PACK_MULTIPLE_MISMATCH",self.qout()["failures"])
    def test_duplicate_supplier(self):
        self.directory["suppliers"].append(copy.deepcopy(self.supplier()))
        self.assertRaises(ValueError,self.report)
    def test_duplicate_entity(self):
        self.supplier(1)["registration_ref"]=self.supplier()["registration_ref"]
        self.assertRaises(ValueError,self.report)
    def test_duplicate_channel(self):
        self.quote(c=1)["channel"]="FBA"
        self.assertRaises(ValueError,self.report)
    def test_duplicate_quote_id(self):
        self.quote(n=1)["quote_id"]=self.quote()["quote_id"]
        self.assertRaises(ValueError,self.report)
    def test_conflicting_reference(self):
        self.quote(n=1)["source_ref"]=self.quote()["source_ref"]
        self.assertRaises(ValueError,self.report)
    def test_cost_recomputed(self):
        a=self.qout()["financial"]["scenarios"][0]
        self.quote()["landed_unit_costs_eur"]["product_eur"]="3.30"
        b=self.qout()["financial"]["scenarios"][0]
        self.assertEqual(D(a["cycle_profit_before_income_tax_eur"])-D(b["cycle_profit_before_income_tax_eur"]),D("40"))
    def test_sample_cost_once(self):
        a=self.qout()["financial"]["scenarios"][0]
        self.quote()["sample_cost_eur"]="11"
        b=self.qout()["financial"]["scenarios"][0]
        self.assertEqual(D(a["cycle_profit_before_income_tax_eur"])-D(b["cycle_profit_before_income_tax_eur"]),D("1"))
    def test_no_inherited_delta(self):
        a=self.qout()["financial"]["scenarios"][0]
        self.assertEqual(a["unit_landed_eur"],"3.25")
        self.assertEqual(a["fixed_cost_eur"],"85.00")
    def test_quantity_comparison(self):
        self.quote()["quantity"]=45
        self.assertFalse(self.qout()["financial"]["quantity_comparable"])
    def test_budget_block(self):
        self.quote()["landed_unit_costs_eur"]["product_eur"]="100"
        f=self.qout()["financial"]
        self.assertFalse(f["reserve_protected_in_all_scenarios"])
    def test_no_actual_shortlist(self):
        r=self.report()
        self.assertEqual(r["research_priority"],[])
        self.assertIsNone(r["commercial_supplier_selection"])
    def test_synthetic_candidate_positive(self):
        for c in ("FBA","FBM"):
            s=self.scenario["baseline_cases"]["PRIVATE_LABEL:"+c]
            s.update(gross_price_gbp="30.00",referral_rate="0.01",fulfilment_gbp="0.10",advertising_gbp="0.10",return_processing_gbp="0.10")
        self.scenario["budget_eur"]="1000"
        self.refresh()
        self.assertEqual(self.row()["status"],"SYNTHETIC_RESEARCH_CANDIDATE")
        self.assertTrue(self.report()["research_priority"])
        self.assertIsNone(self.report()["commercial_supplier_selection"])
    def test_upstream_block(self):
        self.rows=[r for r in self.rows if r["kind"]=="INDIVIDUAL_REVIEW"]
        self.scenario=demo_scenario(build_brief(self.products,self.rows,NOW,START,END))
        self.e=assess(self.products,self.rows,NOW,START,END,self.scenario)
        self.directory=demo_directory(self.e)
        self.assertEqual(self.row()["status"],"WITHHELD_UPSTREAM")
        self.assertIsNone(self.qout()["financial"])
    def test_empty_directory(self):
        self.directory["suppliers"]=[]
        self.assertEqual(self.report()["suppliers"],[])
    def test_flags(self):
        r=self.report()
        for k in ("provider_requests","production_writes","authorized_spend_eur","supplier_messages_sent","rfqs_sent","sample_orders","orders_placed"):
            self.assertEqual(r[k],0)
        for k in ("live_enabled","production_ready","commercial_eligible","purchases_enabled","manufacturing_authorized","comparison_complete"):
            self.assertIs(r[k],False)
        self.assertIsNone(r["actual_supplier_count"])
        self.assertIsNone(r["actual_quotes"])
