import copy,json,unittest
from pathlib import Path
from phase44c_strategy import build_strategy,render
class StrategyTests(unittest.TestCase):
    def setUp(self):
        self.p,self.o,self.s=[json.loads(Path(x).read_text()) for x in ('fixtures/phase44b/products.json','fixtures/phase44a/phase43h-operations-report.json','fixtures/phase44c/strategies.json')]
    def run_report(self): return build_strategy(self.p,self.o,self.s)
    def row(self,id='SIM-001'): return next(x for x in self.run_report()['products'] if x['product_id']==id)
    def test_generic(self): self.assertEqual(self.row()['recommendations']['500']['strategy'],'GENERIC')
    def test_private(self): self.assertEqual(self.row('SIM-002')['recommendations']['1000']['strategy'],'PRIVATE_LABEL')
    def test_budget(self): self.assertIsNone(self.row('SIM-002')['recommendations']['500']['strategy'])
    def test_missing_permission(self): self.assertEqual(self.row()['scenarios'][0]['status'],'PENDING_EVIDENCE')
    def test_failed_gate(self):
        self.s['options']['SIM-001']['GENERIC']['gates']['ip_clearance']=False; self.assertEqual(self.row()['scenarios'][1]['status'],'REJECTED')
    def test_missing_cost(self):
        del self.s['options']['SIM-001']['GENERIC']['economics']['costs_eur']; self.assertEqual(self.row()['scenarios'][1]['status'],'PENDING_EVIDENCE')
    def test_flags(self):
        self.s['purchases_enabled']=True
        with self.assertRaises(ValueError): self.run_report()
    def test_unknown_id(self):
        self.s['options']['bad']={}
        with self.assertRaises(ValueError): self.run_report()
    def test_rejected_baselines(self): self.assertTrue(all(x['recommendations']['1000']['strategy'] is None for x in self.run_report()['products'] if x['baseline_status']=='REJECTED'))
    def test_no_live(self): self.assertEqual(self.run_report()['verified_live_opportunities'],0)
    def test_incomplete(self): self.assertFalse(self.row()['recommendations']['500']['comparison_complete'])
    def test_escape(self):
        self.p['products'][0]['name']='<script>alert(1)</script>'; self.assertNotIn('<script>',render(self.run_report()))
    def test_tie(self):
        opts=self.s['options']['SIM-001']; opts['PRIVATE_LABEL']['economics']=copy.deepcopy(opts['GENERIC']['economics']); self.assertEqual(self.row()['recommendations']['500']['status'],'TIE_REVIEW')
    def test_invalid_gate(self):
        self.s['options']['SIM-001']['GENERIC']['gates']['ip_clearance']='true'
        with self.assertRaises(ValueError): self.run_report()
