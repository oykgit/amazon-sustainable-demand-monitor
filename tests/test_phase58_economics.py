import copy
from decimal import Decimal as D
import hashlib
import unittest
from phase52_architecture import canonical
from phase55_competitor_gap import demo_inputs,NOW,START,END
from phase57_branding import build_brief
from phase58_economics import assess,demo,demo_scenario,digest,parse_case,number,KEYS,STRESSES

class EconomicsTests(unittest.TestCase):
    def setUp(self):
        self.products,self.rows=demo_inputs()
        self.brief=build_brief(self.products,self.rows,NOW,START,END)
        self.s=demo_scenario(self.brief)
        self.pid=next(iter(self.s["proposal_increments"]))
    def r(self,s=None):
        return assess(self.products,self.rows,NOW,START,END,self.s if s is None else s)
    def case(self,key="GENERIC:FBA:BASELINE"):
        return next(c for c in self.r()["cases"] if c["case_id"]==key)
    def base(self,key="GENERIC:FBA:BASELINE"):
        return self.case(key)["scenarios"][0]
    def raw(self,key="GENERIC:FBA"):
        return self.s["baseline_cases"][key]
    def test_demo(self):
        self.assertEqual(demo()["status"],"OFFLINE_IMPROVEMENT_ECONOMICS_READY")
    def test_all_modes(self):
        self.assertEqual({c["case_id"].replace(":BASELINE","") for c in self.r()["cases"] if c["variant"]=="BASELINE"},KEYS)
    def test_count(self):
        self.assertEqual(len(self.r()["cases"]),8)
    def test_stresses(self):
        self.assertEqual([x["scenario"] for x in self.case()["scenarios"]],[s[0] for s in STRESSES])
    def test_funding_cap(self):
        r=self.r()
        self.assertEqual((r["budget_eur"],r["protected_reserve_eur"],r["spending_limit_eur"]),("750.00","150.00","600.00"))
    def test_budget_low(self):
        self.s["budget_eur"]="499.99"
        self.assertRaises(ValueError,self.r)
    def test_budget_high(self):
        self.s["budget_eur"]="1000.01"
        self.assertRaises(ValueError,self.r)
    def test_reserve_low(self):
        self.s["reserve_rate"]="0.19"
        self.assertRaises(ValueError,self.r)
    def test_reserve_full(self):
        self.s["reserve_rate"]="1"
        self.assertRaises(ValueError,self.r)
    def test_budget_breach(self):
        self.raw()["product_eur"]="100"
        c=self.case()
        self.assertFalse(c["reserve_protected_in_all_scenarios"])
        self.assertFalse(c["scenarios"][0]["reserve_protected"])
    def test_stressed_budget_breach(self):
        self.s["budget_eur"]="500"
        self.raw()["product_eur"]="2.50"
        c=self.case()
        self.assertTrue(c["scenarios"][0]["reserve_protected"])
        self.assertFalse(c["reserve_protected_in_all_scenarios"])
    def test_moq(self):
        self.raw()["moq"]=41
        self.assertEqual(self.case()["status"],"MOQ_OR_PACK_MULTIPLE_BLOCKED")
    def test_pack_multiple(self):
        self.raw()["pack_multiple"]=3
        self.assertEqual(self.case()["status"],"MOQ_OR_PACK_MULTIPLE_BLOCKED")
    def test_improved_moq(self):
        self.s["proposal_increments"][self.pid]["FBA"]["moq"]=41
        self.assertEqual(self.case("PRIVATE_LABEL:FBA:IMPROVEMENT:"+self.pid)["status"],"MOQ_OR_PACK_MULTIPLE_BLOCKED")
    def test_unknown_cost(self):
        self.raw()["product_eur"]=None
        c=self.case()
        self.assertEqual(c["status"],"PENDING_COST_EVIDENCE")
        self.assertIn("product_eur",c["missing_fields"])
        self.assertIsNone(c["scenarios"])
    def test_unknown_delta(self):
        self.s["proposal_increments"][self.pid]["FBA"]["manufacturing_eur_per_unit"]=None
        self.assertEqual(self.case("PRIVATE_LABEL:FBA:IMPROVEMENT:"+self.pid)["status"],"PENDING_COST_EVIDENCE")
    def test_unknown_fx(self):
        self.raw()["fx_eur_per_gbp"]=None
        self.assertIsNone(self.case()["scenarios"])
    def test_zero_allowed_explicit(self):
        self.raw()["duty_eur"]="0"
        self.assertEqual(self.case()["status"],"SYNTHETIC_SCENARIO_ONLY")
    def test_invalid_numeric(self):
        for v in (float("nan"),float("inf"),1.1,True,"NaN","-1","1e3","0.0000001"):
            with self.subTest(v=v): self.assertRaises(ValueError,number,v,"test")
    def test_invalid_rate(self):
        self.raw()["return_rate"]="1.01"
        self.assertRaises(ValueError,self.r)
    def test_invalid_fx_zero(self):
        self.raw()["fx_eur_per_gbp"]="0"
        self.assertRaises(ValueError,self.r)
    def test_invalid_qty(self):
        self.raw()["quantity"]=True
        self.assertRaises(ValueError,self.r)
    def test_missing_case(self):
        del self.s["baseline_cases"]["GENERIC:FBA"]
        self.assertRaises(ValueError,self.r)
    def test_missing_field(self):
        del self.raw()["freight_eur"]
        self.assertRaises(ValueError,self.r)
    def test_unrecognized_delta_id(self):
        self.s["proposal_increments"]["fabricated"]=self.s["proposal_increments"][self.pid]
        self.assertRaises(ValueError,self.r)
    def test_live_scenario_blocked(self):
        self.s["evidence_kind"]="LIVE"
        self.assertRaises(ValueError,self.r)
    def test_wrong_brief_hash(self):
        self.s["brief_sha256"]="0"*64
        self.assertRaises(ValueError,self.r)
    def test_actual_evidence_blocked(self):
        self.rows[0]["evidence_kind"]="LIVE"
        self.assertRaises(ValueError,self.r)
    def test_full_return(self):
        self.raw()["return_rate"]="1"
        x=self.base()
        self.assertEqual(x["units_returned"],x["units_shipped"])
        self.assertEqual(x["net_receipts_eur"],"0.00")
        self.assertIsNone(x["break_even_gross_price_gbp"])
        self.assertIsNone(x["margin_pct"])
    def test_zero_sales(self):
        self.raw()["sell_through"]="0"
        x=self.base()
        self.assertEqual(x["units_unsold"],40)
        self.assertEqual(x["net_receipts_eur"],"0.00")
        self.assertLess(D(x["cycle_profit_before_income_tax_eur"]),0)
    def test_ceil_returns_floor_sales(self):
        self.raw()["sell_through"]="0.91"; self.raw()["return_rate"]="0.05"
        x=self.base()
        self.assertEqual((x["units_shipped"],x["units_returned"],x["units_retained"]),(36,2,34))
    def test_unsold_charged(self):
        x=self.base()
        self.assertEqual(D(x["inventory_cost_eur"]),D(x["unit_landed_eur"])*40)
    def test_return_no_referral_refund(self):
        x=self.base()
        self.assertEqual(x["referral_cost_eur"],"62.04")
    def test_break_even(self):
        x=self.base()
        self.raw()["gross_price_gbp"]=x["break_even_gross_price_gbp"]
        self.assertGreaterEqual(D(self.base()["cycle_profit_before_income_tax_eur"]),0)
    def test_known_arithmetic(self):
        x=self.base()
        self.assertEqual(x["cycle_profit_before_income_tax_eur"],"23.13")
    def test_no_price_or_return_advantage(self):
        a=self.base("PRIVATE_LABEL:FBA:BASELINE")
        b=self.base("PRIVATE_LABEL:FBA:IMPROVEMENT:"+self.pid)
        for k in ("gross_price_gbp","units_shipped","units_returned","units_retained","net_receipts_eur"):
            self.assertEqual(a[k],b[k])
    def test_incremental_cost(self):
        r=self.r()
        self.assertEqual(len(r["improvement_comparisons"]),2)
        for x in r["improvement_comparisons"]:
            self.assertEqual(x["incremental_landed_eur_per_unit"],"0.55")
            self.assertEqual(x["incremental_cycle_profit_eur"],"-72.00")
    def test_cost_precision(self):
        self.s["proposal_increments"][self.pid]["FBA"]["manufacturing_eur_per_unit"]="0.001"
        x=self.r()["improvement_comparisons"][0]
        self.assertEqual(x["incremental_cycle_profit_eur"],"-56.04")
    def test_understress_no_priority(self):
        self.assertEqual(self.r()["research_priority"],[])
        self.assertIsNone(self.r()["commercial_rank"])
    def test_digest_and_inputs(self):
        r=self.r()
        self.assertEqual(r["phase57_report_sha256"],digest(self.brief))
        self.assertEqual(r["scenario_sha256"],digest(self.s))
        self.assertEqual(r["synthetic_input"],self.s)
    def test_order(self):
        self.assertEqual(self.r(),assess(list(reversed(self.products)),list(reversed(self.rows)),NOW,START,END,self.s))
    def test_safety_gate(self):
        x=copy.deepcopy(self.rows[0]);x["source_id"]="safety:fixture";x["payload"]["topic"]="Sharp edge";x["payload"]["sentiment"]="NEGATIVE"
        self.rows.append(x)
        s=demo_scenario(build_brief(self.products,self.rows,NOW,START,END))
        r=self.r(s)
        self.assertEqual(r["assessment_status"],"PENDING_EVIDENCE")
        self.assertEqual(r["cases"],[])
        self.assertIn("SAFETY_CONTEXT_REVIEW_REQUIRED",r["blockers"])
    def test_no_proposals_gate(self):
        self.rows=[x for x in self.rows if x["kind"]!="AGGREGATE_TOPIC"]
        s=demo_scenario(build_brief(self.products,self.rows,NOW,START,END))
        self.assertEqual(self.r(s)["cases"],[])
    def test_actual_claims_withheld(self):
        r=self.r()
        for k in ("actual_profit_eur","actual_demand","actual_quotes","commercial_rank"): self.assertIsNone(r[k])
        for k in ("verified_fee_schedule","verified_tax_treatment","verified_fx","verified_payout_timing","improvement_price_premium_assumed","improvement_return_reduction_assumed","commercial_eligible","purchases_enabled","live_enabled","production_ready"): self.assertIs(r[k],False)
        for k in ("provider_requests","authorized_spend_eur","production_writes"): self.assertEqual(r[k],0)
    def test_multi_proposals(self):
        # Give packaging damage a second cross-brand product without replacing weak handle.
        row=copy.deepcopy(next(r for r in self.rows if r["kind"]=="AGGREGATE_TOPIC" and r["payload"]["topic"]=="Packaging damage"))
        row["asin"]="TEST000002";row["source_id"]="packaging:second"
        self.rows.append(row)
        s=demo_scenario(build_brief(self.products,self.rows,NOW,START,END))
        r=self.r(s)
        self.assertEqual(len(r["cases"]),12)
        self.assertEqual(len(r["improvement_comparisons"]),6)
        bundles=[c for c in r["cases"] if c["variant"]=="ALL_IMPROVEMENTS_ADDITIVE_COST_ASSUMPTION"]
        self.assertEqual(len(bundles),2)
        self.assertTrue(all(len(c["proposal_ids"])==2 for c in bundles))
    def test_subpenny_price_rejected(self):
        self.raw()["gross_price_gbp"]="9.999"
        self.assertRaises(ValueError,self.r)
    def test_synthetic_priority_when_stress_passes(self):
        self.s["budget_eur"]="1000"
        self.raw()["gross_price_gbp"]="30.00"
        self.raw()["product_eur"]="0.10"
        self.raw()["fulfilment_gbp"]="0.10"
        self.raw()["advertising_gbp"]="0.10"
        self.raw()["return_processing_gbp"]="0.10"
        self.raw()["referral_rate"]="0.01"
        r=self.r()
        self.assertIn("GENERIC:FBA:BASELINE",[x["case_id"] for x in r["research_priority"]])
        self.assertIsNone(r["commercial_rank"])
