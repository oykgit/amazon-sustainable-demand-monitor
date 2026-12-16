import copy
import json
import unittest
from phase55_competitor_gap import compare, demo, demo_inputs, NOW, START, END

class GapTests(unittest.TestCase):
    def setUp(self):
        self.products, self.rows = demo_inputs()
    def report(self, products=None, rows=None):
        return compare(self.products if products is None else products,
                       self.rows if rows is None else rows, NOW, START, END)
    def agg(self, r=None):
        return (self.report() if r is None else r)["aggregate_only"]
    def weakness(self, name):
        return next(x for x in self.agg()["weakness_hypotheses"] if x["theme"] == name)
    def test_demo(self):
        self.assertEqual(demo()["status"], "OFFLINE_COMPETITOR_GAP_ANALYSIS_READY")
    def test_aggregate_coverage(self):
        self.assertEqual(self.agg()["coverage"]["eligible_product_count"], 3)
    def test_review_coverage(self):
        self.assertEqual(self.report()["individual_reviews"]["coverage"]["eligible_brand_count"], 2)
    def test_review_threshold(self):
        rows = [r for r in self.rows if r["source_id"] != "review:1:0"]
        self.assertEqual(self.report(rows=rows)["individual_reviews"]["coverage"]["gate"], "PENDING_EVIDENCE")
    def test_aggregate_only(self):
        r = self.report(rows=[r for r in self.rows if r["kind"] == "AGGREGATE_TOPIC"])
        self.assertEqual(r["individual_reviews"]["coverage"]["eligible_product_count"], 0)
        self.assertEqual(r["aggregate_only"]["coverage"]["eligible_product_count"], 3)
    def test_review_only(self):
        r = self.report(rows=[r for r in self.rows if r["kind"] == "INDIVIDUAL_REVIEW"])
        self.assertEqual(r["aggregate_only"]["coverage"]["eligible_product_count"], 0)
        self.assertEqual(r["aggregate_only"]["weakness_hypotheses"], [])
    def test_recurrence(self):
        self.assertEqual(self.weakness("DURABILITY")["classification"], "RECURRING_PROVISIONAL")
        self.assertEqual(self.weakness("DURABILITY")["product_count"], 2)
    def test_isolated(self):
        self.assertEqual(self.weakness("PACKAGING")["classification"], "ISOLATED_IN_SAMPLE")
    def test_strength(self):
        x = next(x for x in self.agg()["strengths_to_verify"] if x["theme"] == "ERGONOMICS")
        self.assertEqual(x["product_count"], 3)
    def test_mixed(self):
        self.assertIn("DURABILITY", [x["theme"] for x in self.agg()["mixed_signals"]])
    def test_exact_topic(self):
        x = next(x for x in self.agg()["exact_provider_topics"] if x["theme"] == "weak handle")
        self.assertEqual(x["product_count"], 2)
        self.assertEqual(sorted(e["mentions"] for e in x["evidence"]), [7, 12])
    def test_unknown_denominator(self):
        self.assertTrue(all(e["denominator"] is None for e in self.weakness("DURABILITY")["evidence"]))
        self.assertIsNone(self.weakness("DURABILITY")["complaint_rate"])
    def test_unknown_counts(self):
        for r in self.rows:
            if r["kind"] == "AGGREGATE_TOPIC" and r["asin"] == "TEST000001":
                r["payload"]["mentions"] = None
        self.assertEqual(self.agg()["coverage"]["gate"], "PENDING_EVIDENCE")
    def test_zero_counts(self):
        for r in self.rows:
            if r["kind"] == "AGGREGATE_TOPIC":
                r["payload"]["mentions"] = 0
        self.assertEqual(self.agg()["weakness_hypotheses"], [])
    def test_two_brands_normalized(self):
        for p in self.products: p["brand"] = "Fixture Alpha" if p["asin"] == "TEST000001" else "FIXTURE  ALPHA"
        self.assertEqual(self.agg()["coverage"]["gate"], "PENDING_EVIDENCE")
    def test_two_products(self):
        p = self.products[:2]; rows = [r for r in self.rows if r["asin"] in {x["asin"] for x in p}]
        self.assertEqual(self.report(p, rows)["aggregate_only"]["coverage"]["gate"], "PENDING_EVIDENCE")
    def test_missing_product(self):
        r = self.report(rows=[r for r in self.rows if r["asin"] != "TEST000003"])
        self.assertEqual(r["products"][2]["aggregate_gate"], "PENDING_EVIDENCE")
    def test_duplicate_identity(self):
        r = self.report(rows=self.rows + [self.rows[0]])
        self.assertEqual(r["duplicate_identities_suppressed"], 1)
    def test_conflict(self):
        r = copy.deepcopy(self.rows[0]); r["payload"]["mentions"] = 123
        self.assertRaises(ValueError, self.report, rows=self.rows+[r])
    def test_duplicate_topic_different_id(self):
        r = copy.deepcopy(self.rows[0]); r["source_id"] = "other"
        self.assertRaises(ValueError, self.report, rows=self.rows+[r])
    def test_cross_product_duplicate_text(self):
        x = next(r for r in self.rows if r["source_id"] == "review:1:0")
        y = next(r for r in self.rows if r["source_id"] == "review:2:0")
        y["payload"]["text"] = x["payload"]["text"].upper()
        r = self.report()
        self.assertEqual([p["distinct_eligible_synthetic_reviews"] for p in r["products"]], [29,29,30])
    def test_blank_text(self):
        next(r for r in self.rows if r["kind"] == "INDIVIDUAL_REVIEW")["payload"]["text"] = "   "
        self.assertEqual(self.report()["products"][0]["excluded_possible_duplicates_or_blank"], 1)
    def test_ratings_not_aspect_polarity(self):
        r = self.report()
        self.assertEqual(r["products"][0]["rating_counts"], {str(i):6 for i in range(1,6)})
        x = r["individual_reviews"]["theme_rating_associations"][0]
        self.assertIn("ASSOCIATION_ONLY", x["interpretation"])
        self.assertIsNone(x["complaint_rate"])
    def test_unknown_missing_features(self):
        self.assertIsNone(self.report()["verified_missing_features"])
    def test_wrong_market(self):
        self.products[0]["marketplace"] = "IE"
        self.assertRaises(ValueError, self.report)
    def test_live_product(self):
        self.products[0]["evidence_kind"] = "LIVE"
        self.assertRaises(ValueError, self.report)
    def test_live_review(self):
        self.rows[0]["evidence_kind"] = "LIVE"
        self.assertRaises(ValueError, self.report)
    def test_ingestible(self):
        self.products[0]["non_ingestible"] = False
        self.assertRaises(ValueError, self.report)
    def test_variant_unknown(self):
        self.products[0]["variant_verified"] = False
        self.assertRaises(ValueError, self.report)
    def test_incompatible_group(self):
        self.products[0]["comparison_group"] = "Other product"
        self.assertRaises(ValueError, self.report)
    def test_duplicate_product(self):
        self.assertRaises(ValueError, self.report, products=self.products+[self.products[0]])
    def test_outside_cohort(self):
        self.rows[0]["asin"] = "TEST999999"
        self.assertRaises(ValueError, self.report)
    def test_expired(self):
        self.rows[0]["expires"] = NOW
        self.assertRaises(ValueError, self.report)
    def test_mismatched_period(self):
        self.rows[0]["period_start"] = "2026-07-01T00:00:00Z"
        self.assertRaises(ValueError, self.report)
    def test_safety_below_gate(self):
        r = copy.deepcopy(self.rows[0]); r["payload"]["topic"] = "Sharp edge"; r["payload"]["sentiment"] = "NEGATIVE"
        self.assertEqual(len(self.report(rows=[r])["safety_context_review"]), 1)
    def test_no_raw_text(self):
        self.assertNotIn("Fixture 1 excerpt 0", json.dumps(self.report()))
    def test_no_commercial_activity(self):
        r = self.report()
        for k in ("live_enabled","production_ready","purchases_enabled","commercial_eligible"):
            self.assertFalse(r[k])
        for k in ("provider_requests","production_writes","authorized_spend_eur"):
            self.assertEqual(r[k],0)
    def test_order(self):
        self.assertEqual(self.report(), self.report(list(reversed(self.products)),list(reversed(self.rows))))
    def test_empty_evidence(self):
        r = self.report(rows=[])
        self.assertEqual(r["aggregate_only"]["coverage"]["gate"], "PENDING_EVIDENCE")
        self.assertEqual(r["individual_reviews"]["coverage"]["gate"], "PENDING_EVIDENCE")
