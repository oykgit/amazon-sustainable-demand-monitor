import copy,json,unittest
from pathlib import Path
from phase44b_opportunities import build_report,render,months
ROOT=Path(__file__).resolve().parents[1]
class Tests(unittest.TestCase):
 def setUp(self):
  self.f=json.loads((ROOT/'fixtures/phase44b/products.json').read_text()); self.o=json.loads((ROOT/'fixtures/phase44a/phase43h-operations-report.json').read_text())
 def report(self): return build_report(self.f,self.o)
 def product(self,i=0): return self.f['products'][i]
 def test_counts(self): self.assertEqual(self.report()['counts'],{'SIMULATED_QUALIFIED':2,'PENDING_EVIDENCE':1,'REJECTED':4})
 def test_rank(self): self.assertEqual([p['rank'] for p in self.report()['products'][:2]],[1,2])
 def test_finance(self):
  m=self.report()['products'][0]['metrics']; self.assertEqual(m['unit_profit_eur'],4);self.assertEqual(m['first_batch_cost_eur'],270);self.assertEqual(m['roi_percent'],44.44);self.assertEqual(m['margin_percent'],30.77)
 def test_budgets(self):
  m=self.report()['products'][1]['metrics']; self.assertFalse(m['affordable_at_500']);self.assertTrue(m['affordable_at_1000'])
 def test_incomplete(self): self.product()['monthly_units'].pop('2026-01');self.assertEqual(self.report()['counts']['PENDING_EVIDENCE'],2)
 def test_missing_cost(self): self.product()['costs_eur'].pop('storage');self.assertEqual(self.report()['counts']['PENDING_EVIDENCE'],2)
 def test_unknown_ingestible(self): self.product()['ingestible']=None;self.assertEqual(self.report()['counts']['PENDING_EVIDENCE'],2)
 def test_no_live(self): self.assertEqual(self.report()['verified_live_opportunities'],0)
 def test_duplicate(self): self.f['products'].append(copy.deepcopy(self.product()));self.assertRaises(ValueError,self.report)
 def test_unsafe(self): self.f['live_authorized']=True;self.assertRaises(ValueError,self.report)
 def test_unsafe_foundation(self): self.o['live_authorized']=True;self.assertRaises(ValueError,self.report)
 def test_non_synthetic(self): self.product()['evidence_kind']='VERIFIED';self.assertRaises(ValueError,self.report)
 def test_negative(self): self.product()['costs_eur']['storage']=-1;self.assertRaises(ValueError,self.report)
 def test_nan(self): self.product()['sale_price_net_vat_eur']=float('nan');self.assertRaises(ValueError,self.report)
 def test_zero_moq(self): self.product()['moq']=0;self.assertRaises(ValueError,self.report)
 def test_extra_month(self): self.product()['monthly_units']['2026-12']=1;self.assertRaises(ValueError,self.report)
 def test_months(self): self.assertEqual(months('2026-01-01')[0],'2025-01');self.assertEqual(len(months('2026-01-01')),12)
 def test_html_escape(self): self.product()['name']='<script>alert(1)</script>';self.assertNotIn('<script>',render(self.report()))
 def test_missing_display(self): self.assertIn('Unavailable',render(self.report()))
 def test_no_purchase(self): self.assertTrue(all(not p['purchase_authorized'] for p in self.report()['products']))
 def test_no_zero_demand_inference(self): self.product()['monthly_units']=None; p=next(p for p in self.report()['products'] if p['product_id']=='SIM-001');self.assertNotIn('minimum_monthly_units',p['metrics'])
 def test_seller_limit(self): self.product()['seller_count']=21;self.assertEqual(self.report()['counts']['REJECTED'],5)
 def test_unknown_market(self): self.product()['marketplace']='US';self.assertRaises(ValueError,self.report)
