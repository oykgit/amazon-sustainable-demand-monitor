import unittest
import datetime as dt
from phase51c_assessment import screen,example,UTC
class Advanced(unittest.TestCase):
    def setUp(self): self.now=dt.datetime(2026,12,15,tzinfo=UTC); self.p=example(self.now)
    def run_screen(self): return screen(self.p,self.now)
    def test_coverage(self): self.assertEqual(self.run_screen()['coverage_months']['price_pence'],12)
    def test_stable(self): self.assertEqual(self.run_screen()['investigation'],'FURTHER_INVESTIGATION')
    def test_never_eligible(self): self.assertFalse(self.run_screen()['commercial_eligible'])
    def test_unknown_sales(self): self.assertIsNone(self.run_screen()['actual_sales'])
    def test_unknown_sellers(self): self.assertIsNone(self.run_screen()['unique_sellers'])
    def test_unknown_share(self): self.assertIsNone(self.run_screen()['buy_box_concentration'])
    def test_no_seasonality_claim(self): self.assertFalse(self.run_screen()['seasonality_verified'])
    def test_no_continuity_claim(self): self.assertFalse(self.run_screen()['continuous_coverage_verified'])
    def test_sparse(self):
        self.p['csv'][1]=self.p['csv'][1][:2]; self.assertEqual(self.run_screen()['investigation'],'INSUFFICIENT_EVIDENCE')
    def test_sparse_ratio(self):
        self.p['csv'][1]=[]; self.assertIsNone(self.run_screen()['observed_price_ratio'])
    def test_risk(self): self.assertEqual(screen(example(self.now,True),self.now)['investigation'],'RISK_REVIEW')
    def test_rank_deterioration(self): self.assertIn('OBSERVED_RANK_DETERIORATION',screen(example(self.now,True),self.now)['risk_flags'])
    def test_offer_risk(self): self.assertIn('HIGH_OBSERVED_OFFER_COUNT',screen(example(self.now,True),self.now)['risk_flags'])
    def test_rank_variability(self): self.assertIn('OBSERVED_RANK_VARIABILITY',screen(example(self.now,True),self.now)['risk_flags'])
    def test_price_decline(self):
        a=self.p['csv'][1]; a[-29::2]=[600]*15; self.assertIn('OBSERVED_PRICE_DECLINE',self.run_screen()['risk_flags'])
    def test_missing_sold(self): self.assertIsNone(self.run_screen()['monthly_sold_indicator_ratio'])
    def test_identity(self):
        self.p['domainId']=1
        with self.assertRaises(ValueError): self.run_screen()
    def test_no_network_classification(self): self.assertEqual(self.run_screen()['evidence_kind'],'SIMULATED')
