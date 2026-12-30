import unittest
from datetime import datetime,timezone
from expanded_commercial_live import analyse
from expanded_variant_review import review
from test_stage5o_product_discovery import product,NOW

NOW_DT=datetime(2026,12,30,12,tzinfo=timezone.utc)
def row(code="PRELIMINARY_DEMAND_REVIEW",asin="B000000001"):
    return dict(result_code=code,asin=asin,family="cleaning_brush",months=12,
                signal_months=12,price_pence=1000,offer_count=3,cost_ceiling_pence=300,
                expires_at="2026-12-30T13:00:00+00:00")
class Live(unittest.TestCase):
    def test_priority_not_opportunity(self):
        r=analyse([row()],NOW_DT)
        p=r["research_queue"][0]
        self.assertEqual(p["indicative_max_landed_cost_gbp"],"3")
        self.assertIsNone(p["roi"]); self.assertIsNone(r["verified_opportunities"])
    def test_holds_never_become_candidates(self):
        r=analyse([row("VARIANT_OR_REDIRECT_HOLD")],NOW_DT)
        self.assertEqual(r["research_queue"],[])
        self.assertEqual(r["commercial_state"],"NO_PRELIMINARY_CANDIDATES")
    def test_expiry_and_dedup(self):
        r=row(); expired={**r,"expires_at":"2026-12-30T12:00:00Z"}
        self.assertEqual(analyse([expired],NOW_DT)["commercial_state"],"NO_VISIBLE_EVIDENCE")
        self.assertEqual(len(analyse([r,r],NOW_DT)["research_queue"]),1)
    def test_invalid_ceiling(self):
        with self.assertRaises(ValueError):analyse([{**row(),"cost_ceiling_pence":1}],NOW_DT)
class Variants(unittest.TestCase):
    def sample(self):
        p=product(title="manual household cleaning brush")
        p.update(parentAsin="B000000002",isRedirectASIN=False,
            variations=[{"asin":p["asin"],"attributes":[{"dimension":"Size","value":"Small"}]}],
            categoryTree=[{"name":"Home & Kitchen"},{"name":"Cleaning brushes"}],
            lastSoldUpdate=NOW)
        start=NOW-365*1440
        p["monthlySoldHistory"]=[v for m in range(12) for v in (start+m*365//12*1440+1,50+m*50)]
        return p
    def test_specific_review_not_confirmation(self):
        self.assertEqual(review(self.sample(),"cleaning_brush",NOW),"VARIANT_SPECIFIC_DEMAND_REVIEW_REQUIRED")
    def test_redirect_parent_or_missing_history_held(self):
        p=self.sample();p["isRedirectASIN"]=True
        self.assertEqual(review(p,"cleaning_brush",NOW),"PARENT_REDIRECT_OR_IDENTITY_HOLD")
        p=self.sample();p["monthlySoldHistory"]=p["monthlySoldHistory"][:2]
        self.assertEqual(review(p,"cleaning_brush",NOW),"VARIANT_MONTHLY_SOLD_EVIDENCE_HOLD")
    def test_risk_remains(self):
        p=self.sample();p["title"]="electric cleaning brush"
        self.assertEqual(review(p,"cleaning_brush",NOW),"RISK_HOLD")
    def test_parent_change_held(self):
        p=self.sample();p["parentAsinHistory"]=[str(NOW-1),"B000000003"]
        self.assertEqual(review(p,"cleaning_brush",NOW),"VARIANT_PARENT_CHANGE_OR_HISTORY_HOLD")
