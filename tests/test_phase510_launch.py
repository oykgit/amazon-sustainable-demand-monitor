import copy
import unittest

from phase55_competitor_gap import demo_inputs,NOW,START,END
from phase56_innovation import recommend
from phase57_branding import build_brief
from phase58_economics import assess,demo_scenario
from phase59_manufacturer import match,demo_directory
from phase510_launch import prepare_launch,demo,digest,APPROVALS,LAUNCH_STAGES

class LaunchTests(unittest.TestCase):
    def setUp(self):
        self.products,self.rows=demo_inputs()
        self.init()
    def init(self):
        self.brand=build_brief(self.products,self.rows,NOW,START,END)
        self.s=demo_scenario(self.brand)
        self.e=assess(self.products,self.rows,NOW,START,END,self.s)
        self.d=demo_directory(self.e)
    def r(self):
        return prepare_launch(self.products,self.rows,NOW,START,END,self.s,self.d)
    def doc(self,kind):
        return next(d["body"] for d in self.r()["documents"] if d["document_type"]==kind)
    def test_demo(self):
        self.assertEqual(demo()["status"],"OFFLINE_MANUFACTURING_LAUNCH_READY")
    def test_six_documents(self):
        self.assertEqual({d["document_type"] for d in self.r()["documents"]},{"PRODUCT_SPECIFICATION","MANUFACTURER_RFQ","SAMPLE_REQUEST","QUALITY_CONTROL_AND_TEST_PLAN","BRANDING_AND_PACKAGING_BRIEF","COMMERCIAL_LAUNCH_PLAN"})
    def test_draft_only(self):
        r=self.r()
        self.assertEqual(r["draft_status"],"INTERNAL_SYNTHETIC_DRAFT_ONLY")
        self.assertTrue(all(d["status"]=="INTERNAL_SYNTHETIC_DRAFT_ONLY" for d in r["documents"]))
    def test_upstream_hashes(self):
        r=self.r()["upstream_digests"]
        self.assertEqual(r["phase56_sha256"],digest(recommend(self.products,self.rows,NOW,START,END)))
        self.assertEqual(r["phase57_sha256"],digest(self.brand))
        self.assertEqual(r["phase58_sha256"],digest(self.e))
        self.assertEqual(r["phase59_sha256"],digest(match(self.products,self.rows,NOW,START,END,self.s,self.d)))
    def test_specification_hash(self):
        r=self.r();spec=copy.deepcopy(self.doc("PRODUCT_SPECIFICATION"))
        sha=spec.pop("specification_sha256"); pid=spec.pop("specification_id")
        self.assertEqual(sha,digest(spec))
        self.assertEqual(pid,r["product_version_id"])
        self.assertEqual(r["specification_sha256"],sha)
    def test_each_doc_version_bound(self):
        r=self.r()
        self.assertTrue(all(d["product_specification_id"]==r["product_version_id"] for d in r["documents"]))
        self.assertEqual(len({d["document_id"] for d in r["documents"]}),6)
    def test_document_integrity(self):
        for d in self.r()["documents"]:
            x=copy.deepcopy(d);sha=x.pop("document_sha256");i=x.pop("document_id")
            self.assertEqual(sha,digest(x));self.assertEqual(i,"D510-"+sha[:24])
    def test_spec_identity_unknown(self):
        p=self.doc("PRODUCT_SPECIFICATION")["product_identity"]
        self.assertIsNone(p["actual_asin"]);self.assertIsNone(p["actual_sku"]);self.assertIsNone(p["actual_brand"])
        self.assertTrue(p["non_ingestible_scope_required"])
    def test_dimensions_not_invented(self):
        p=self.doc("PRODUCT_SPECIFICATION")["physical_specification"]
        self.assertTrue(all(v is None for k,v in p.items() if k!="status"))
    def test_design_requirement_traceable(self):
        p=self.doc("PRODUCT_SPECIFICATION")["design_requirements"][0]
        self.assertEqual(p["feedback_topic"],"weak handle")
        self.assertEqual(p["proposal_id"],self.e["source_proposals"][0]["proposal_id"])
        self.assertTrue(p["evidence"])
        self.assertEqual(p["status"],"UNVERIFIED_CONCEPT_NOT_PRODUCTION_INSTRUCTION")
    def test_retained_strength(self):
        p=self.doc("PRODUCT_SPECIFICATION")["design_requirements"][0]
        self.assertEqual(p["retained_strengths"][0]["topic"],"comfortable grip")
        self.assertTrue(p["mixed_signals"])
    def test_clearance_pending(self):
        s=self.doc("PRODUCT_SPECIFICATION")["ip_and_safety"]
        self.assertEqual(s["status"],"PENDING_QUALIFIED_REVIEW")
        self.assertFalse(s["ip_cleared"] or s["safety_cleared"])
    def test_rfq_unaddressed(self):
        x=self.doc("MANUFACTURER_RFQ")
        for k in ("recipient","supplier_id","requested_quantity","requested_delivery_date","requested_price"): self.assertIsNone(x[k])
        self.assertFalse(x["dispatch_authorized"] or x["binding_order"])
    def test_rfq_requirements(self):
        x=self.doc("MANUFACTURER_RFQ")
        s=" ".join(x["body_requirements"])
        for word in ("MOQ","expiry","payment","delivery scope","sample"): self.assertIn(word,s)
    def test_sample_unaddressed(self):
        x=self.doc("SAMPLE_REQUEST")
        for k in ("recipient","supplier_id","quantity","sample_cost_eur","shipping_address","sample_result"): self.assertIsNone(x[k])
        self.assertFalse(x["sample_order_authorized"])
    def test_qc_proposal_and_strength(self):
        checks=self.doc("QUALITY_CONTROL_AND_TEST_PLAN")["checks"]
        self.assertTrue(any("cycles before failure" in x["metric"] for x in checks))
        self.assertTrue(any("accepting feature performance" in x["metric"] for x in checks))
    def test_qc_unknown_limits(self):
        x=self.doc("QUALITY_CONTROL_AND_TEST_PLAN")
        for check in x["checks"]:
            for k in ("sample_size","acceptance_limit","baseline_result","sample_result","release_decision"): self.assertIsNone(check[k])
        self.assertEqual(x["release_status"],"NOT_AUTHORIZED")
    def test_qc_traceability(self):
        x=self.doc("QUALITY_CONTROL_AND_TEST_PLAN")
        self.assertIn("receiving inspection",x["inspection_stages"])
        self.assertTrue(any("batch traceability" in c["metric"] for c in x["checks"]))
    def test_brand_packaging_link(self):
        b=self.doc("BRANDING_AND_PACKAGING_BRIEF")
        self.assertEqual(b["source_branding_brief_id"],self.brand["brief"]["brief_id"])
        self.assertIsNone(b["approved_artwork"]);self.assertFalse(b["print_release_authorized"])
        self.assertEqual(b["product_information_and_labelling"]["approved_claims"],[])
    def test_launch_channels(self):
        p=self.doc("COMMERCIAL_LAUNCH_PLAN")
        self.assertEqual({x["channel"] for x in p["channels"]},{"FBA","FBM"})
        self.assertIsNone(p["selected_channel"])
    def test_strategy_choice_pending(self):
        self.assertIn("BRANDED_RESELLING_GENERIC_PRIVATE_LABEL",self.doc("COMMERCIAL_LAUNCH_PLAN")["strategy_status"])
    def test_launch_values_pending(self):
        p=self.doc("COMMERCIAL_LAUNCH_PLAN")
        for k in ("listing_title","listing_price_gbp","inventory_quantity","actual_demand","actual_profit","launch_date"): self.assertIsNone(p[k])
    def test_stages_complete(self):
        stages=self.r()["launch_stages"]
        self.assertEqual([x["stage"] for x in stages],[x[0] for x in LAUNCH_STAGES])
        self.assertTrue(all(x["status"]=="BLOCKED_PENDING_APPROVAL" for x in stages))
        self.assertTrue(all(k in APPROVALS for x in stages for k in x["required_approval_keys"]))
    def test_all_approvals_pending(self):
        g=self.r()["approvals"]
        self.assertEqual(set(g),set(APPROVALS))
        self.assertTrue(all(v.startswith("PENDING") for v in g.values()))
    def test_separate_owner_gates(self):
        g=self.r()["approvals"]
        for k in ("owner_external_enquiry_approval","owner_sample_purchase_approval","owner_production_purchase_approval","owner_listing_and_launch_approval"):
            self.assertIn(k,g)
    def test_launch_blocked(self):
        r=self.r()
        self.assertEqual(r["launch_status"],"BLOCKED_NOT_AUTHORIZED")
        self.assertIn("NO_SYNTHETIC_SUPPLIER_PASSING_ALL_GATES_AND_STRESS",r["launch_blockers"])
        self.assertIsNone(r["selected_supplier"])
        self.assertTrue(all(not d["external_release_authorized"] for d in r["documents"]))
    def test_synthetic_supplier_pass_still_blocks(self):
        for c in ("FBA","FBM"):
            self.s["baseline_cases"]["PRIVATE_LABEL:"+c].update(gross_price_gbp="30.00",referral_rate="0.01",fulfilment_gbp="0.10",advertising_gbp="0.10",return_processing_gbp="0.10")
        self.s["budget_eur"]="1000"
        self.e=assess(self.products,self.rows,NOW,START,END,self.s)
        self.d=demo_directory(self.e)
        r=self.r()
        self.assertTrue(r["synthetic_research_priority"])
        self.assertEqual(r["launch_status"],"BLOCKED_NOT_AUTHORIZED")
        self.assertIsNone(r["selected_supplier"])
        self.assertIn("OWNER_AUTHORIZATION_PENDING",r["launch_blockers"])
    def test_budget_link(self):
        b=self.r()["budget"]
        self.assertEqual((b["synthetic_budget_eur"],b["modeled_reserve_eur"],b["modeled_spending_limit_eur"]),("750.00","150.00","600.00"))
        self.assertFalse(b["real_budget_verified"])
    def test_post_launch_handoff(self):
        r=self.r(); h=r["post_launch_handoff"]
        self.assertEqual(h["product_version_id"],r["product_version_id"])
        self.assertIsNone(h["release_timestamp"])
        self.assertIsNone(h["actual_asin"])
        self.assertIn("units sold",h["required_observation_fields"])
        self.assertIn("seasonality",h["comparison_rule"])
    def test_supplier_quote_change_does_not_change_spec(self):
        a=self.r()
        self.d["suppliers"][0]["quotes"][0]["sample_cost_eur"]="99"
        b=self.r()
        self.assertEqual(a["product_version_id"],b["product_version_id"])
        self.assertNotEqual(a["upstream_digests"]["phase59_sha256"],b["upstream_digests"]["phase59_sha256"])
    def test_feedback_change_changes_version(self):
        a=self.r()["product_version_id"]
        next(r for r in self.rows if r["kind"]=="AGGREGATE_TOPIC" and r["payload"]["topic"]=="Weak handle")["payload"]["mentions"]+=1
        self.init()
        self.assertNotEqual(a,self.r()["product_version_id"])
    def test_stable_replay(self):
        a=self.r()
        self.products.reverse();self.rows.reverse()
        self.assertEqual(a,self.r())
    def test_no_proposals_no_documents(self):
        self.rows=[x for x in self.rows if x["kind"]=="INDIVIDUAL_REVIEW"]
        self.init()
        r=self.r()
        self.assertEqual(r["documents"],[])
        self.assertIsNone(r["product_version_id"])
        self.assertEqual(r["draft_status"],"PENDING_EVIDENCE")
    def test_safety_blocks_all_documents(self):
        x=copy.deepcopy(self.rows[0]);x["source_id"]="safety:fixture";x["payload"]["topic"]="Sharp edge";x["payload"]["sentiment"]="NEGATIVE"
        self.rows.append(x);self.init()
        r=self.r()
        self.assertEqual(r["documents"],[])
        self.assertIn("SAFETY_CONTEXT_REVIEW_REQUIRED",r["launch_blockers"])
    def test_unverified_directory_blocked(self):
        self.d["source"]="REAL_PROVIDER"
        self.assertRaises(ValueError,self.r)
    def test_tampered_economics_hash(self):
        self.d["economics_sha256"]="0"*64
        self.assertRaises(ValueError,self.r)
    def test_live_evidence_rejected(self):
        self.rows[0]["evidence_kind"]="LIVE"
        self.assertRaises(ValueError,self.r)
    def test_ingestible_rejected(self):
        self.products[0]["non_ingestible"]=False
        self.assertRaises(ValueError,self.r)
    def test_no_external_actions(self):
        r=self.r()
        for k in ("provider_requests","production_writes","authorized_spend_eur","emails_sent","supplier_messages_sent","rfqs_sent","sample_orders","purchase_orders","listings_created","ads_created"):
            self.assertEqual(r[k],0)
        for k in ("live_enabled","production_ready","commercial_eligible","purchases_enabled","prototype_authorized","manufacturing_authorized","external_dispatch_authorized","listing_authorized","launch_authorized"):
            self.assertIs(r[k],False)
