import copy
import hashlib
import json
import unittest
from phase52_architecture import canonical, validate
from phase55_competitor_gap import compare, demo_inputs, NOW, START, END
from phase56_innovation import recommend, demo, RULES

class InnovationTests(unittest.TestCase):
    def setUp(self):
        self.products, self.rows = demo_inputs()
    def report(self, products=None, rows=None):
        return recommend(self.products if products is None else products,
                         self.rows if rows is None else rows, NOW, START, END)
    def candidate(self):
        return self.report()["proposals"][0]
    def topics(self, name):
        return [r for r in self.rows if r["kind"] == "AGGREGATE_TOPIC" and r["payload"]["topic"].casefold()==name]
    def replace_weak(self, name):
        for r in self.topics("weak handle"): r["payload"]["topic"] = name
    def test_demo(self):
        self.assertEqual(demo()["status"], "OFFLINE_PRODUCT_INNOVATION_READY")
    def test_one_candidate(self):
        self.assertEqual([x["topic"] for x in self.report()["proposals"]], ["weak handle"])
    def test_isolated_investigation(self):
        self.assertEqual({x["topic"] for x in self.report()["investigations"]},{"unpleasant smell","packaging damage"})
        self.assertTrue(all("ISOLATED_SIGNAL" in x["reasons"] for x in self.report()["investigations"]))
    def test_evidence_digests(self):
        expected={validate(r,NOW)["digest"] for r in self.rows}
        p=self.candidate()
        self.assertEqual(len(p["evidence"]),2)
        for e in p["evidence"] + [e for s in p["retained_strengths"] for e in s["evidence"]]:
            self.assertIn(e["source_digest"],expected)
    def test_retain_grip(self):
        self.assertEqual([s["topic"] for s in self.candidate()["retained_strengths"]], ["comfortable grip"])
    def test_grip_validation(self):
        x=self.candidate()["validation_plan"]["strength_checks"][0]
        self.assertEqual(x["topic"], "comfortable grip")
        self.assertTrue(x["metric"])
        self.assertIn("no lower",x["target"])
    def test_mixed_durability(self):
        self.assertEqual(self.candidate()["mixed_signals"][0]["theme"],"DURABILITY")
    def test_positive_durable_handle_not_ignored(self):
        self.assertIn("durable handle",[s["topic"] for s in self.candidate()["other_positive_signals"]])
    def test_mechanism_and_measurement(self):
        p=self.candidate()
        self.assertTrue(p["proposed_change"] and p["mechanism_hypothesis"])
        for key in ("primary_metric","directional_target","protocol","baseline"):
            self.assertTrue(p["validation_plan"][key])
        for key in ("sample_size","acceptance_threshold","results"):
            self.assertIsNone(p["validation_plan"][key])
    def test_ip_pending(self):
        self.assertEqual(self.candidate()["ip_review"]["status"],"PENDING")
    def test_safety_pending(self):
        self.assertEqual(self.candidate()["safety_review"]["status"],"PENDING")
    def test_economics_pending(self):
        e=self.candidate()["economics"]
        self.assertEqual(e["status"],"PENDING_PHASE_5_8")
        for key in ("price_premium_eur","profit_uplift_eur","return_reduction","incremental_cost_eur","manufacturing_feasibility","willingness_to_pay"):
            self.assertIsNone(e[key])
    def test_missing_features_unknown(self):
        self.assertIsNone(self.report()["verified_missing_features"])
    def test_rate_unknown(self):
        self.assertIsNone(self.candidate()["complaint_rate"])
        self.assertIsNone(self.candidate()["confirmed_root_cause"])
    def test_report_digest(self):
        g=compare(self.products,self.rows,NOW,START,END)
        self.assertEqual(self.report()["phase55_report_sha256"],hashlib.sha256(canonical(g).encode()).hexdigest())
    def test_id_stable_under_reorder(self):
        self.assertEqual(self.report(),self.report(list(reversed(self.products)),list(reversed(self.rows))))
    def test_id_changes_with_evidence(self):
        old=self.candidate()["proposal_id"]
        self.topics("weak handle")[0]["payload"]["mentions"]+=1
        self.assertNotEqual(old,self.candidate()["proposal_id"])
    def test_no_reviews_as_aspect_polarity(self):
        r=self.report(rows=[r for r in self.rows if r["kind"]=="INDIVIDUAL_REVIEW"])
        self.assertEqual(r["proposals"],[])
        self.assertIn("NO_PROPOSALS_FROM_STAR_PROXY",r["individual_review_aspect_polarity"])
    def test_aggregate_only(self):
        r=self.report(rows=[r for r in self.rows if r["kind"]=="AGGREGATE_TOPIC"])
        self.assertEqual(len(r["proposals"]),1)
        self.assertEqual(r["coverage"]["individual_review"]["gate"],"PENDING_EVIDENCE")
    def test_incomplete_coverage(self):
        r=self.report(rows=[r for r in self.rows if r["asin"]!="TEST000003"])
        self.assertEqual(r["proposals"],[])
        self.assertTrue(all("COHORT_COVERAGE_PENDING" in p["reasons"] for p in r["investigations"]))
    def test_within_brand_not_enough(self):
        self.products[0]["brand"]="Fixture Beta"
        self.products[2]["brand"]="Fixture Alpha"
        r=self.report()
        x=next(x for x in r["investigations"] if x["topic"]=="weak handle")
        self.assertIn("CROSS_BRAND_RECURRENCE_PENDING",x["reasons"])
    def test_no_retained_strength(self):
        r=self.report(rows=[r for r in self.rows if r not in self.topics("comfortable grip")])
        self.assertFalse(r["proposals"])
        self.assertTrue(all("RETAINED_STRENGTH_EVIDENCE_PENDING" in x["reasons"] for x in r["investigations"]))
    def test_unknown_exact_topic(self):
        self.replace_weak("Unspecified poor quality")
        r=self.report()
        self.assertFalse(r["proposals"])
        self.assertIn("NO_SPECIFIC_VALIDATED_RULE",next(x for x in r["investigations"] if x["topic"]=="unspecified poor quality")["reasons"])
    def test_distinct_exact_topics_not_combined(self):
        self.topics("weak handle")[0]["payload"]["topic"]="Flimsy construction"
        self.assertEqual(self.report()["proposals"],[])
    def test_zero_counts_not_support(self):
        self.topics("weak handle")[0]["payload"]["mentions"]=0
        self.assertEqual(self.report()["proposals"],[])
    def test_unknown_counts_not_support(self):
        self.topics("weak handle")[0]["payload"]["mentions"]=None
        self.assertEqual(self.report()["proposals"],[])
    def test_safety_context_blocks(self):
        x=copy.deepcopy(self.rows[0]); x["source_id"]="safety:fixture"; x["payload"]["topic"]="Sharp edge"; x["payload"]["sentiment"]="NEGATIVE"
        r=self.report(rows=self.rows+[x])
        self.assertTrue(r["safety_context_review"])
        self.assertFalse(r["proposals"])
        self.assertTrue(all("SAFETY_CONTEXT_REVIEW_REQUIRED" in x["reasons"] for x in r["investigations"]))
    def test_packaging_recurrence(self):
        self.replace_weak("Packaging damage")
        # avoid duplicate topic under different IDs on first ASIN
        self.rows=[r for r in self.rows if r["kind"]!="AGGREGATE_TOPIC" or r["payload"]["topic"]!="Packaging damage" or r["asin"]!="TEST000001"] + [next(r for r in self.topics("packaging damage") if r["asin"]=="TEST000001")]
        p=self.candidate()
        self.assertEqual(p["theme"],"PACKAGING")
        self.assertIn("transit",p["validation_plan"]["protocol"])
    def test_material_rule(self):
        self.replace_weak("Unpleasant smell")
        self.assertEqual(self.candidate()["theme"],"MATERIALS")
    def test_all_catalog_rules_are_testable(self):
        for topic,rule in RULES.items():
            with self.subTest(topic=topic):
                self.assertEqual(len(rule),6)
                self.assertTrue(all(rule))
    def test_duplicate_replay_does_not_change_proposal(self):
        self.assertEqual(self.candidate(),self.report(rows=self.rows+[self.rows[0]])["proposals"][0])
    def test_conflicting_identity_rejected(self):
        x=copy.deepcopy(self.rows[0]);x["payload"]["mentions"]=500
        self.assertRaises(ValueError,self.report,rows=self.rows+[x])
    def test_expired_rejected(self):
        self.rows[0]["expires"]=NOW
        self.assertRaises(ValueError,self.report)
    def test_live_rejected(self):
        self.rows[0]["evidence_kind"]="LIVE"
        self.assertRaises(ValueError,self.report)
    def test_ingestibles_rejected(self):
        self.products[0]["non_ingestible"]=False
        self.assertRaises(ValueError,self.report)
    def test_empty_evidence(self):
        r=self.report(rows=[])
        self.assertFalse(r["proposals"] or r["investigations"])
    def test_no_raw_review_export(self):
        self.assertNotIn("Fixture 1 excerpt 0",json.dumps(self.report()))
    def test_no_authorization(self):
        r=self.report()
        for k in ("live_enabled","production_ready","prototype_authorized","purchases_enabled","commercial_eligible"):
            self.assertIs(r[k],False)
        for k in ("provider_requests","production_writes","authorized_spend_eur"):
            self.assertEqual(r[k],0)
        self.assertFalse(self.candidate()["prototype_authorized"])
    def test_priority_not_profit(self):
        self.assertIn("not commercial value",self.report()["priority_basis"])
        self.assertEqual(self.candidate()["research_priority"],1)
