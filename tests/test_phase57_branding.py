import copy
import hashlib
import json
import re
import unittest

from phase52_architecture import canonical, validate
from phase55_competitor_gap import demo_inputs, NOW, START, END
from phase56_innovation import recommend
from phase57_branding import build_brief, demo, COST_ITEMS

class BrandingTests(unittest.TestCase):
    def setUp(self):
        self.products,self.rows=demo_inputs()
    def report(self,products=None,rows=None):
        return build_brief(self.products if products is None else products,
                           self.rows if rows is None else rows,NOW,START,END)
    def brief(self):
        return self.report()["brief"]
    def weak(self):
        return [r for r in self.rows if r["kind"]=="AGGREGATE_TOPIC" and r["payload"]["topic"]=="Weak handle"]
    def test_demo(self):
        self.assertEqual(demo()["status"],"OFFLINE_BRANDING_PACKAGING_READY")
    def test_draft_only(self):
        self.assertEqual(self.report()["brief_status"],"PROVISIONAL_DRAFT_ONLY")
    def test_phase56_digest(self):
        p=recommend(self.products,self.rows,NOW,START,END)
        self.assertEqual(self.report()["phase56_report_sha256"],hashlib.sha256(canonical(p).encode()).hexdigest())
    def test_evidence_trace(self):
        expected={validate(r,NOW)["digest"] for r in self.rows}
        b=self.brief()
        self.assertEqual(b["source_proposals"][0]["topic"],"weak handle")
        for e in b["source_proposals"][0]["evidence"]:
            self.assertIn(e["source_digest"],expected)
    def test_retained_strength(self):
        self.assertEqual([x["topic"] for x in self.brief()["retained_strengths"]],["comfortable grip"])
    def test_mixed_signals_preserved(self):
        self.assertTrue(self.brief()["source_proposals"][0]["mixed_signals"])
    def test_differentiator_unverified(self):
        x=self.brief()["positioning"]["potential_differentiators"][0]
        self.assertEqual(x["claim_status"],"UNVERIFIED_DO_NOT_PUBLISH")
    def test_no_verified_preference(self):
        self.assertFalse(self.brief()["positioning"]["customer_preference_proven"])
        self.assertIsNone(self.brief()["positioning"]["willingness_to_pay"])
    def test_brand_name_pending(self):
        b=self.brief()["brand_identity"]
        self.assertIsNone(b["name"])
        self.assertIn("PENDING",b["name_status"])
    def test_two_distinct_original_directions(self):
        options=self.brief()["brand_identity"]["design_options"]
        self.assertEqual(len(options),2)
        self.assertNotEqual(options[0]["palette"],options[1]["palette"])
        for x in options:
            self.assertEqual(x["basis"],"EXPLORATORY_DESIGN_CHOICE")
            self.assertTrue(x["logo_direction"] and x["typography"] and x["layout"])
            self.assertTrue(all(re.fullmatch(r"#[A-F0-9]{6}",c["hex"]) for c in x["palette"]))
    def test_no_actual_artwork(self):
        b=self.brief()["brand_identity"]
        self.assertIsNone(b["logo_artwork"])
        self.assertIsNone(b["font_files"])
    def test_branding_evidence_missing(self):
        b=self.brief()["brand_identity"]
        self.assertEqual(b["evidence_status"],"NO_RECURRING_BRANDING_SIGNAL_ESTABLISHED")
        self.assertEqual(b["targeted_improvements"],[])
    def test_recurring_branding(self):
        for r in self.weak(): r["payload"]["topic"]="Poor branding"
        b=self.brief()["brand_identity"]
        self.assertEqual(b["evidence_status"],"PROVISIONAL_RECURRING_SIGNAL")
        self.assertEqual(b["targeted_improvements"][0]["topic"],"poor branding")
    def test_design_signal(self):
        for r in self.weak(): r["payload"]["topic"]="Poor appearance"
        self.assertEqual(self.brief()["brand_identity"]["targeted_improvements"][0]["theme"],"DESIGN")
    def test_colour_preference_unknown(self):
        self.assertFalse(self.brief()["brand_identity"]["palette_preference_verified"])
    def test_trademark_review_pending(self):
        self.assertEqual(self.brief()["brand_identity"]["legal_clearance_status"],"PENDING_QUALIFIED_REVIEW")
    def test_isolated_packaging_not_design_basis(self):
        p=self.brief()["packaging"]
        self.assertEqual(p["targeted_improvements"],[])
        self.assertEqual(p["unresolved_feedback"][0]["topic"],"packaging damage")
        self.assertEqual(p["unresolved_feedback"][0]["status"],"INVESTIGATION_ONLY")
    def test_packaging_recurrence(self):
        # Replace second weak-handle topic with packaging complaint so existing
        # first product's packaging and second product match without duplicates.
        self.weak()[1]["payload"]["topic"]="Packaging damage"
        p=self.brief()["packaging"]
        self.assertEqual(p["evidence_status"],"PROVISIONAL_RECURRING_SIGNAL")
        self.assertEqual(p["targeted_improvements"][0]["topic"],"packaging damage")
    def test_sustainability_recurrence(self):
        for r in self.weak(): r["payload"]["topic"]="Excessive packaging"
        self.assertEqual(self.brief()["packaging"]["targeted_improvements"][0]["theme"],"SUSTAINABILITY")
    def test_package_material_unselected(self):
        p=self.brief()["packaging"]
        self.assertIsNone(p["selected_material"])
        self.assertIsNone(p["dimensions_mm"])
        self.assertTrue(all(x["material"] is None for x in p["options"]))
    def test_package_durability_metric(self):
        p=self.brief()["packaging"]["durability_plan"]
        self.assertTrue(p["metric"] and p["target_direction"])
        for k in ("results","threshold","sample_size"): self.assertIsNone(p[k])
    def test_unboxing(self):
        p=self.brief()["packaging"]["unboxing"]
        self.assertGreater(len(p["draft_sequence"]),1)
        self.assertIsNone(p["results"])
        self.assertFalse(p["customer_satisfaction_verified"])
    def test_gift_unknown(self):
        self.assertIsNone(self.brief()["packaging"]["gift_suitability"]["verified"])
    def test_label_checklist(self):
        p=self.brief()["product_information_and_labelling"]
        self.assertIsNone(p["approved_print_text"])
        self.assertTrue(all(f["value"] is None and f["status"]=="VERIFY_APPLICABILITY_AND_CONTENT" for f in p["fields"]))
        self.assertEqual(p["approved_claims"],[])
    def test_environmental_no_claims(self):
        p=self.brief()["environmental_performance"]
        self.assertEqual(p["approved_environmental_claims"],[])
        for k in ("verified_recyclability","verified_recycled_content","environmental_benefit"):
            self.assertIsNone(p[k])
    def test_environmental_measurement(self):
        metrics=self.brief()["environmental_performance"]["metrics"]
        self.assertGreaterEqual(len(metrics),3)
        self.assertTrue(all(x["baseline"] is None and x["candidate"] is None for x in metrics))
    def test_costs_unknown_not_zero(self):
        p=self.brief()["economics_handoff"]
        self.assertEqual(p["status"],"PENDING_PHASE_5_8")
        self.assertEqual(tuple(x["item"] for x in p["cost_items"]),COST_ITEMS)
        for x in p["cost_items"]:
            self.assertIsNone(x["baseline_eur"])
            self.assertIsNone(x["candidate_eur"])
        for k in ("price_premium_eur","profit_uplift_eur","return_reduction","moq","budget_limit_eur"):
            self.assertIsNone(p[k])
    def test_approval_gates(self):
        p=self.brief()["approvals"]
        self.assertTrue(all(x=="PENDING" for k,x in p.items() if k!="print_release"))
        self.assertEqual(p["print_release"],"NOT_AUTHORIZED")
    def test_no_external_action(self):
        r=self.report()
        for k in ("live_enabled","commercial_eligible","production_ready","prototype_authorized","artwork_approved","manufacturing_authorized","purchases_enabled"):
            self.assertIs(r[k],False)
        for k in ("provider_requests","production_writes","emails_sent","authorized_spend_eur"): self.assertEqual(r[k],0)
    def test_low_coverage_blocks(self):
        r=self.report(rows=[x for x in self.rows if x["asin"]!="TEST000003"])
        self.assertIsNone(r["brief"])
        self.assertIn("COHORT_COVERAGE_PENDING",r["blockers"])
    def test_no_proposals_blocks(self):
        r=self.report(rows=[x for x in self.rows if x not in self.weak()])
        self.assertIsNone(r["brief"])
        self.assertIn("NO_PROVISIONAL_INNOVATION_CONCEPT",r["blockers"])
    def test_safety_blocks(self):
        x=copy.deepcopy(self.rows[0]);x["source_id"]="safety:fixture";x["payload"]["topic"]="Sharp edge";x["payload"]["sentiment"]="NEGATIVE"
        r=self.report(rows=self.rows+[x])
        self.assertIsNone(r["brief"])
        self.assertIn("SAFETY_CONTEXT_REVIEW_REQUIRED",r["blockers"])
    def test_individual_only_blocks(self):
        self.assertIsNone(self.report(rows=[x for x in self.rows if x["kind"]=="INDIVIDUAL_REVIEW"])["brief"])
    def test_aggregate_only(self):
        r=self.report(rows=[x for x in self.rows if x["kind"]=="AGGREGATE_TOPIC"])
        self.assertIsNotNone(r["brief"])
        self.assertEqual(r["coverage"]["individual_review"]["gate"],"PENDING_EVIDENCE")
    def test_empty_evidence(self):
        self.assertIsNone(self.report(rows=[])["brief"])
    def test_order_deterministic(self):
        self.assertEqual(self.report(),self.report(list(reversed(self.products)),list(reversed(self.rows))))
    def test_version_identity_changes(self):
        old=self.brief()["brief_id"]
        self.weak()[0]["payload"]["mentions"]+=1
        self.assertNotEqual(old,self.brief()["brief_id"])
    def test_live_rejected(self):
        self.rows[0]["evidence_kind"]="LIVE"
        self.assertRaises(ValueError,self.report)
    def test_ingestible_rejected(self):
        self.products[0]["non_ingestible"]=False
        self.assertRaises(ValueError,self.report)
    def test_expired_rejected(self):
        self.rows[0]["expires"]=NOW
        self.assertRaises(ValueError,self.report)
    def test_conflict_rejected(self):
        x=copy.deepcopy(self.rows[0]);x["payload"]["mentions"]=500
        self.assertRaises(ValueError,self.report,rows=self.rows+[x])
    def test_no_review_text(self):
        self.assertNotIn("Fixture 1 excerpt 0",json.dumps(self.report()))
    def test_evaluation_pending(self):
        self.assertEqual(self.report()["independent_evaluation"],"PENDING_PHASE54_LABELLED_EVALUATION")
