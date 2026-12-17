import copy
import unittest
from phase55_competitor_gap import demo_inputs,NOW,START,END
from phase57_branding import build_brief
from phase58_economics import assess,demo_scenario
from phase59_manufacturer import demo_directory
from phase510_launch import prepare_launch
from phase511_feedback import monitor,demo,demo_feedback,digest

class FeedbackTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.p,cls.rows=demo_inputs()
        cls.s=demo_scenario(build_brief(cls.p,cls.rows,NOW,START,END))
        cls.d=demo_directory(assess(cls.p,cls.rows,NOW,START,END,cls.s))
        cls.l=prepare_launch(cls.p,cls.rows,NOW,START,END,cls.s,cls.d)
        cls.f=demo_feedback(cls.l)
    def setUp(self):
        self.feedback=copy.deepcopy(self.f)
    def r(self):
        return monitor(self.p,self.rows,NOW,START,END,self.s,self.d,self.feedback)
    def row(self,role="AFTER",ch="FBA"):
        return next(x for x in self.feedback["rows"] if x["source_id"]=="FIXTURE:"+role+":"+ch)
    def comp(self,ch="FBA"):
        return next(x for x in self.r()["comparisons"] if x["channel"]==ch)
    def test_demo(self):
        self.assertEqual(demo()["status"],"OFFLINE_POST_LAUNCH_MONITORING_READY")
    def test_launch_binding(self):
        self.assertEqual(self.r()["phase510_report_sha256"],digest(self.l))
    def test_actual_launch_not_claimed(self):
        r=self.r();self.assertEqual(r["actual_launch_status"],"BLOCKED_NOT_AUTHORIZED");self.assertFalse(r["actual_product_released"])
        for k in ("actual_asin","actual_sku","actual_sales","actual_reviews","actual_returns","actual_profit_eur","causal_effect"):self.assertIsNone(r[k])
    def test_versions(self):
        p=self.r()["periods"]
        self.assertNotEqual(p["before"]["version_id"],p["after"]["version_id"])
        self.assertEqual(p["after"]["version_id"],self.l["product_version_id"])
        self.assertEqual(p["after"]["specification_sha256"],self.l["specification_sha256"])
    def test_two_channels(self):
        self.assertEqual({x["channel"] for x in self.r()["comparisons"]},{"FBA","FBM"})
    def test_periods(self):
        self.assertEqual(self.r()["periods"]["window_days"],28)
        self.assertEqual(self.r()["periods"]["return_followup_days"],30)
    def test_return_rate(self):
        r=self.comp();self.assertEqual(r["before"]["return_rate_pct"],"20.00");self.assertEqual(r["after"]["return_rate_pct"],"10.00")
        self.assertEqual(r["changes"]["return_rate_change_pp"],"-10.00")
    def test_mean_rating(self):
        r=self.comp();self.assertEqual(r["changes"]["mean_rating_change"],"0.50")
        self.assertEqual(r["after"]["review_count"],40)
    def test_profit_difference(self):
        r=self.comp();self.assertEqual(r["changes"]["cycle_profit_change_eur"],"100.00")
    def test_unknown_cost(self):
        self.row()["cycle_costs_eur"]=None
        r=self.comp()
        self.assertIsNone(r["after"]["cycle_profit_before_income_tax_eur"])
        self.assertIsNone(r["changes"]["cycle_profit_change_eur"])
        self.assertEqual(r["changes"]["financial_comparison_status"],"PENDING_COST_EVIDENCE")
    def test_mix_flag(self):
        m=self.r()["sales_mix"]
        self.assertEqual(m["status"],"SHIFT_FLAGGED")
        self.assertEqual(m["channels"][0]["change_pp"],"16.67")
        self.assertIsNone(m["pooled_rate_comparison"])
    def test_seasonality(self):
        self.assertIn("UNCONTROLLED",self.r()["seasonality_status"])
    def test_durability_decrease(self):
        t=self.comp()["changes"]["topic_changes"]["DURABILITY"]
        self.assertEqual(t["change_pp"],"-15.00");self.assertEqual(t["before_denominator"],40)
    def test_packaging_increase(self):
        t=self.comp()["changes"]["topic_changes"]["PACKAGING"]
        self.assertEqual(t["change_pp"],"17.50")
        self.assertTrue(any(x["topic"]=="PACKAGING" for x in self.comp()["alerts"]))
    def test_branding_alert(self):
        self.assertTrue(any(x["topic"]=="BRANDING" for x in self.comp()["alerts"]))
    def test_return_increase_alert(self):
        self.assertTrue(any(x["type"]=="RETURN_RATE_INCREASE" for x in self.comp("FBM")["alerts"]))
    def test_reasons_unattributed(self):
        x=self.comp()["after"]
        self.assertEqual(x["unattributed_return_count"],3)
        self.assertIsNone(x["return_reason_counts"]["OTHER_REPORTED"])
    def test_reason_comparison(self):
        x=self.comp()["changes"]["return_reason_changes"]["PACKAGING_REPORTED"]
        self.assertEqual(x["before_return_denominator"],12)
        self.assertEqual(x["after_return_denominator"],8)
    def test_small_sample_no_trend_alert(self):
        x=self.row();x["rating_counts"]={str(i):1 for i in range(1,6)};x["negative_topic_counts"]={"PACKAGING":5}
        r=self.comp()
        self.assertEqual(r["changes"]["review_sample_gate"],"PENDING_EVIDENCE")
        self.assertFalse(any(x["type"]=="EMERGING_COMPLAINT_SIGNAL" for x in r["alerts"]))
    def test_safety_low_sample(self):
        x=self.row();x["rating_counts"]={str(i):1 for i in range(1,6)};x["negative_topic_counts"]={"SAFETY":1}
        self.assertEqual(self.r()["recommendation_status"],"SAFETY_REVIEW_REQUIRED")
    def test_safety_before(self):
        self.row("BEFORE")["negative_topic_counts"]["SAFETY"]=1
        self.assertTrue(any(x["type"]=="SAFETY_CONTEXT_REVIEW" and x["period_role"]=="BEFORE" for x in self.r()["alerts"]))
    def test_rating_decline(self):
        self.row()["rating_counts"]={"1":20,"2":10,"3":5,"4":3,"5":2}
        self.assertTrue(any(x["type"]=="RATING_DECLINE" for x in self.comp()["alerts"]))
    def test_missing_channel(self):
        self.feedback["rows"].remove(self.row())
        r=self.r()
        self.assertEqual(r["comparison_status"],"LIMITED_SAMPLE_OR_EVIDENCE");self.assertEqual(r["sales_mix"]["status"],"PENDING_EVIDENCE")
    def test_missing_topics_not_zero(self):
        del self.row()["negative_topic_counts"]["PACKAGING"]
        t=self.comp()["changes"]["topic_changes"]["PACKAGING"]
        self.assertIsNone(t["after_mentions"]);self.assertIsNone(t["change_pp"])
    def test_missing_rating(self):
        x=self.row();x["rating_counts"]=None;x["negative_topic_counts"]=None
        self.assertIsNone(self.comp()["after"]["mean_rating"])
    def test_zero_denominator(self):
        x=self.row();x["units_shipped"]=0;x["units_returned"]=0;x["return_reasons"]=None;x["net_receipts_eur"]="0"
        self.assertIsNone(self.comp()["after"]["return_rate_pct"])
    def test_excess_returns(self):
        self.row()["units_returned"]=81
        self.assertRaises(ValueError,self.r)
    def test_reasons_exceed_returns(self):
        self.row()["return_reasons"]={"PRODUCT_QUALITY_REPORTED":9}
        self.assertRaises(ValueError,self.r)
    def test_mentions_exceed_denominator(self):
        self.row()["negative_topic_counts"]["PACKAGING"]=41
        self.assertRaises(ValueError,self.r)
    def test_noninteger_count(self):
        self.row()["units_shipped"]=True
        self.assertRaises(ValueError,self.r)
    def test_wrong_version(self):
        self.row()["version_id"]="FAKE"
        self.assertRaises(ValueError,self.r)
    def test_wrong_spec_hash(self):
        self.row()["specification_sha256"]="0"*64
        self.assertRaises(ValueError,self.r)
    def test_wrong_launch_hash(self):
        self.feedback["launch_sha256"]="0"*64
        self.assertRaises(ValueError,self.r)
    def test_unequal_windows(self):
        self.feedback["after"]["end"]="2027-02-25T00:00:00Z"
        self.assertRaises(ValueError,self.r)
    def test_overlap(self):
        a=self.feedback["after"];a.update(start="2027-01-28T00:00:00Z",end="2027-02-25T00:00:00Z",released_at="2027-01-28T00:00:00Z")
        self.assertRaises(ValueError,self.r)
    def test_before_release(self):
        self.feedback["after"]["released_at"]="2027-02-01T00:00:00Z"
        self.assertRaises(ValueError,self.r)
    def test_immature_return_cutoff(self):
        self.row()["observed_through"]="2027-03-01T00:00:00Z"
        self.assertRaises(ValueError,self.r)
    def test_expired_evidence(self):
        self.row()["expires_at"]="2027-04-01T00:00:00Z"
        self.assertRaises(ValueError,self.r)
    def test_future_collection(self):
        self.row()["collected_at"]="2027-04-02T00:00:00Z"
        self.assertRaises(ValueError,self.r)
    def test_duplicate_replay(self):
        self.feedback["rows"].append(copy.deepcopy(self.row()))
        self.assertEqual(self.r()["duplicates_suppressed"],1)
    def test_duplicate_conflict(self):
        x=copy.deepcopy(self.row());x["units_shipped"]=99;self.feedback["rows"].append(x)
        self.assertRaises(ValueError,self.r)
    def test_overlapping_summary(self):
        x=copy.deepcopy(self.row());x["source_id"]="FIXTURE:NEW";self.feedback["rows"].append(x)
        self.assertRaises(ValueError,self.r)
    def test_live_source(self):
        self.row()["evidence_kind"]="LIVE"
        self.assertRaises(ValueError,self.r)
    def test_no_actual_access(self):
        r=self.r()
        for k in ("provider_requests","production_writes","authorized_spend_eur","emails_sent","orders_placed"):self.assertEqual(r[k],0)
        for k in ("live_enabled","production_ready","commercial_eligible","purchases_enabled","manufacturing_authorized"):self.assertIs(r[k],False)
        self.assertTrue(all(not x["causal_claim"] and not x["automatic_modification_authorized"] for x in r["alerts"]))
    def test_no_evidence(self):
        self.feedback["rows"]=[]
        self.assertEqual(self.r()["comparison_status"],"PENDING_EVIDENCE")
        self.assertEqual(self.r()["recommendation_status"],"PENDING_EVIDENCE")
    def test_investigations_linked(self):
        r=self.r()
        x=next(x for x in r["next_version_investigations"] if x["topic"]=="PACKAGING")
        self.assertEqual(x["current_version_id"],self.l["product_version_id"])
        self.assertEqual(len(x["evidence_digests"]),4)
        self.assertFalse(x["new_specification_authorized"])
    def test_safety_blocks_change_investigations(self):
        self.row()["negative_topic_counts"]["SAFETY"]=1
        self.assertEqual(self.r()["next_version_investigations"],[])
    def test_upstream_no_spec(self):
        rows=[x for x in self.rows if x["kind"]=="INDIVIDUAL_REVIEW"]
        s=demo_scenario(build_brief(self.p,rows,NOW,START,END))
        d=demo_directory(assess(self.p,rows,NOW,START,END,s))
        l=prepare_launch(self.p,rows,NOW,START,END,s,d)
        f=demo_feedback(l)
        x=monitor(self.p,rows,NOW,START,END,s,d,f)
        self.assertEqual(x["comparison_status"],"PENDING_EVIDENCE")
        self.assertEqual(x["comparisons"],[])
        self.assertFalse(x["actual_product_released"])
