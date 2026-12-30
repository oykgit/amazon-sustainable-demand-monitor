import unittest
from expanded_indicative_analysis import assess
from expanded_discovery_screen import screen
from expanded_campaign import execute,SUCCESS
from test_expanded_campaign import Ledger,fixture
from test_stage5o_product_discovery import product,NOW

class AnalysisTests(unittest.TestCase):
    def item(self):
        p=product()
        p["fbaFees"]={"lastUpdate":NOW,"pickAndPackFee":250}
        p["referralFeePercentage"]=15
        return p
    def test_fee_scenario(self):
        p=self.item()
        result=assess(p,screen(p,"cleaning_brush",NOW),NOW)
        self.assertEqual(result["status"],"INDICATIVE_FEE_SCENARIO")
        self.assertEqual(result["max_landed_pence"],275)
        self.assertEqual(result["referral_pence"],225)
    def test_missing_stale_and_invalid(self):
        for pct in (None,float("nan"),False,0,101):
            p=self.item();p["referralFeePercentage"]=pct
            self.assertEqual(assess(p,screen(p,"cleaning_brush",NOW),NOW)["status"],"FEE_EVIDENCE_UNAVAILABLE")
        p=self.item();p["fbaFees"]["lastUpdate"]=NOW-5000
        self.assertEqual(assess(p,screen(p,"cleaning_brush",NOW),NOW)["status"],"FEE_EVIDENCE_UNAVAILABLE")
    def test_nonzero_closing_fee_held(self):
        p=self.item();p["variableClosingFee"]=500
        self.assertEqual(assess(p,screen(p,"cleaning_brush",NOW),NOW)["status"],"FEE_EVIDENCE_UNAVAILABLE")
    def test_variant_remains_held(self):
        p=self.item();p["parentAsin"]="B000000099"
        p["isRedirectASIN"]=False
        p["variations"]=[{"asin":p["asin"],"attributes":[{"dimension":"Colour","value":"blue"}]}]
        start=NOW-365*1440
        p["monthlySoldHistory"]=[v for m in range(12) for v in (start+(m*365//12)*1440+1,20)]
        p["lastSoldUpdate"]=NOW
        row=screen(p,"cleaning_brush",NOW)
        self.assertEqual(row["result_code"],"VARIANT_OR_REDIRECT_HOLD")
        self.assertIsNone(row["asin"])
        self.assertEqual(assess(p,row,NOW),{"status":"VARIANT_HISTORY_REVIEW_READY"})
    def test_campaign_with_same_allowance(self):
        class Enhanced(Ledger):
            def finish_with_previews(self,rows,previews):
                self.previews=previews
                return self.finish(rows)
        l=Enhanced(); responses=iter(fixture())
        def fetch(req,deadline,gate):
            assert gate()
            response=next(responses)
            for p in response.get("products",[]):
                p["fbaFees"]={"lastUpdate":NOW,"pickAndPackFee":250}
                p["referralFeePercentage"]=15
            return response
        self.assertEqual(execute(l,fetch,NOW),SUCCESS)
        self.assertEqual(sum(l.actual),140)
        self.assertEqual(len(l.cost),19)
        self.assertEqual(len(l.previews),70)
        self.assertIn("INDICATIVE_FEE_SCENARIO",[x["status"] for x in l.previews if x])
