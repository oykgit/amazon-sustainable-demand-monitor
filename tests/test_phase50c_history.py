import unittest,json
from pathlib import Path
from phase50c_history import build
class HistoryTests(unittest.TestCase):
    def setUp(self):
        self.h=json.loads(Path('fixtures/phase50c/history.json').read_text()); self.a=self.h['products']['TEST000001']; self.b=self.h['products']['TEST000002']; self.m=next(iter(self.a['months']))
    def report(self): return build(Path('fixtures/phase50b/feed.json'),self.h)
    def row(self): return self.report()['products'][0]
    def test_pass(self): self.assertEqual(self.row()['status'],'SIMULATED_HISTORY_SCREEN_PASSED')
    def test_proxy(self): self.assertEqual(self.report()['products'][1]['status'],'PENDING_EVIDENCE')
    def test_proxy_no_sales(self): self.assertIsNone(self.report()['products'][1]['metrics']['minimum_monthly_units'])
    def test_proxy_invalid_units(self):
        self.b['months'][self.m]['units']=50
        with self.assertRaises(ValueError): self.report()
    def test_missing_month(self):
        del self.a['months'][self.m]; self.assertEqual(self.row()['status'],'PENDING_EVIDENCE')
    def test_low_demand(self):
        self.a['months'][self.m]['units']=0; self.assertEqual(self.row()['status'],'SIMULATED_REJECTED')
    def test_concentration(self):
        self.a['months'][self.m]['units']=1000; self.assertIn('Peak month concentration exceeds threshold',self.row()['reasons'])
    def test_price(self):
        self.a['months'][self.m]['median_price_pence']=5000; self.assertEqual(self.row()['status'],'SIMULATED_REJECTED')
    def test_sellers(self):
        self.a['seller_count']=21; self.assertEqual(self.row()['status'],'SIMULATED_REJECTED')
    def test_stale(self):
        self.a['seller_as_of']='2026-11-01'; self.assertEqual(self.row()['status'],'PENDING_EVIDENCE')
    def test_future(self):
        self.a['seller_as_of']='2026-12-02'
        with self.assertRaises(ValueError): self.report()
    def test_invalid_number(self):
        self.a['months'][self.m]['units']=True
        with self.assertRaises(ValueError): self.report()
    def test_excluded(self): self.assertEqual(self.report()['counts']['NOT_ELIGIBLE_FOR_HISTORY'],2)
    def test_estimates(self):
        self.a['demand_basis']='ESTIMATED_UNITS'; self.assertEqual(self.row()['status'],'PENDING_EVIDENCE')
    def test_unknown_identity(self):
        self.h['products']['UNKNOWN']=self.a
        with self.assertRaises(ValueError): self.report()
    def test_safety(self):
        r=self.report(); self.assertFalse(r['production_ready']); self.assertEqual(r['verified_live_opportunities'],0)
    def test_live_rejected(self):
        self.h['mode']='LIVE'
        with self.assertRaises(ValueError): self.report()
