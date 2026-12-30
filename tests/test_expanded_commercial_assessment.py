import unittest
from dataclasses import replace
from datetime import datetime,timezone,timedelta
from decimal import Decimal
from expanded_commercial_assessment import *

NOW=datetime(2026,12,30,12,tzinfo=timezone.utc)
ASIN="B000000001"
def scenario(strategy="GENERIC"):
    evidence=tuple(Evidence(k,"synthetic:"+k,ASIN,strategy,NOW-timedelta(minutes=1),
                            NOW+timedelta(hours=1),"PASS") for k in sorted(REQUIRED))
    costs=Costs(100,20,10,15,5,0,100,150,10,30,20,10,150,1000,1000,100)
    return Scenario(ASIN,strategy,1200,12,12,5,NOW+timedelta(hours=1),"LOW",costs,
                    Decimal("120"),75000,evidence)

class Assessment(unittest.TestCase):
    def test_complete_is_never_confirmed(self):
        r=assess(scenario(),NOW)
        self.assertEqual(r["status"],"OFFLINE_EVIDENCE_READY")
        self.assertFalse(r["confirmed"])
        self.assertEqual(r["landed_pence"],150)
        self.assertEqual(r["contribution_pence"],580)
        self.assertEqual(r["illustrative_net_pence"],570)
        self.assertEqual(r["required_eur_cents"],58800)
    def test_missing_source_and_expiry(self):
        s=scenario()
        r=assess(replace(s,evidence=()),NOW)
        self.assertEqual(r["status"],"REVIEW_REQUIRED")
        self.assertIn("MISSING_EVIDENCE:ip",r["reasons"])
        self.assertNotIn("illustrative_net_pence",r)
        self.assertIn("PRELIMINARY_SCREEN_INVALID_OR_EXPIRED",assess(s,NOW+timedelta(hours=1))["reasons"])
    def test_risk_cannot_be_promoted(self):
        s=scenario(); e=replace(s.evidence[0],status="FAIL")
        r=assess(replace(s,evidence=(e,)+s.evidence[1:]),NOW)
        self.assertEqual(r["status"],"REVIEW_REQUIRED")
    def test_wrong_scope_and_fake_live(self):
        s=scenario()
        for e in (replace(s.evidence[0],asin="B000000002"),
                  replace(s.evidence[0],mode="LIVE_VERIFIED"),
                  replace(s.evidence[0],strategy="PRIVATE_LABEL")):
            self.assertEqual(assess(replace(s,evidence=(e,)+s.evidence[1:]),NOW)["status"],"REVIEW_REQUIRED")
    def test_capital_budget_and_loss(self):
        s=scenario()
        self.assertIn("CAPITAL_EXCEEDS_BUDGET_AFTER_RESERVE",assess(replace(s,budget_eur_cents=50000),NOW)["reasons"])
        r=assess(replace(s,costs=replace(s.costs,unit_purchase=700)),NOW)
        self.assertIn("ECONOMICS_BELOW_SCREENING_THRESHOLDS",r["reasons"])
    def test_rank_and_duplicate(self):
        s=scenario()
        p=scenario("PRIVATE_LABEL")
        p=replace(p,evidence=())
        self.assertEqual(rank([p,s],NOW)[0]["strategy"],"GENERIC")
        with self.assertRaises(ValueError): rank([s,s],NOW)
    def test_invalid_inputs(self):
        s=scenario()
        for n in (False,-1,1.9):
            with self.assertRaises(ValueError):assess(replace(s,costs=replace(s.costs,unit_duty=n)),NOW)
        with self.assertRaises(ValueError):assess(replace(s,eur_cents_per_gbp_pound=Decimal("NaN")),NOW)
