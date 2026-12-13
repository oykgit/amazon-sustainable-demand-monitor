import copy,json,unittest
from pathlib import Path
from phase44e_launch import build_launch,render
class LaunchTests(unittest.TestCase):
    def setUp(self):
        self.p,self.o,self.s,self.h,self.q=[json.loads(Path(x).read_text()) for x in ('fixtures/phase44b/products.json','fixtures/phase44a/phase43h-operations-report.json','fixtures/phase44c/strategies.json','fixtures/phase44d/health.json','fixtures/phase44e/quotes.json')]
    def report(self): return build_launch(self.p,self.o,self.s,self.h,self.q)
    def row(self,pid='SIM-001'): return next(p for p in self.report()['products'] if p['product_id']==pid)
    def test_generic(self): self.assertEqual(self.row()['plans']['500']['selected']['quote_id'],'Q-A')
    def test_private(self): self.assertEqual(self.row('SIM-002')['plans']['1000']['selected']['strategy'],'PRIVATE_LABEL')
    def test_budget(self): self.assertIsNone(self.row('SIM-002')['plans']['500']['selected'])
    def test_fba(self): self.assertEqual(self.row()['plans']['500']['selected']['route'],'FBA')
    def test_sample(self): self.assertEqual(self.row()['plans']['500']['selected']['metrics']['first_batch_cost_eur'],270)
    def test_missing_sample_inspection(self): self.assertEqual(self.row()['suppliers'][2]['routes'][0]['status'],'PENDING_EVIDENCE')
    def test_failed_compliance(self):
        self.q['quotes']['SIM-001'][0]['gates']['product_compliance']=False; self.assertEqual(self.row()['suppliers'][0]['routes'][0]['status'],'REJECTED')
    def test_expired_quote(self):
        self.q['quotes']['SIM-001'][0]['valid_until']='2026-12-10'; self.assertEqual(self.row()['suppliers'][0]['routes'][0]['status'],'PENDING_EVIDENCE')
    def test_missing_route(self):
        del self.q['quotes']['SIM-001'][0]['routes']['FBA']; self.assertEqual(self.row()['suppliers'][0]['routes'][0]['status'],'PENDING_EVIDENCE')
    def test_no_inherited_cost(self):
        del self.q['quotes']['SIM-001'][0]['routes']['FBA']['economics']['costs_eur']; self.assertEqual(self.row()['suppliers'][0]['routes'][0]['status'],'PENDING_EVIDENCE')
    def test_route_infeasible(self):
        self.q['quotes']['SIM-001'][0]['routes']['FBA']['route_feasible']=False; self.assertEqual(self.row()['suppliers'][0]['routes'][0]['status'],'REJECTED')
    def test_duplicate(self):
        self.q['quotes']['SIM-001'].append(copy.deepcopy(self.q['quotes']['SIM-001'][0])); self.assertRaises(ValueError,self.report)
    def test_unsafe(self):
        self.q['purchases_enabled']=True; self.assertRaises(ValueError,self.report)
    def test_unknown_product(self):
        self.q['quotes']['UNKNOWN']=[]; self.assertRaises(ValueError,self.report)
    def test_allocations(self):
        for b,a in self.report()['allocations'].items(): self.assertAlmostEqual(a['allocated_eur']+a['unallocated_investable_eur']+a['reserve_eur'],int(b)); self.assertLessEqual(a['allocated_eur'],int(b)*.8)
    def test_combined_budget(self): self.assertEqual(len(self.report()['allocations']['1000']['deferred_product_ids']),1)
    def test_rejected_baselines(self): self.assertTrue(all(not p['plans']['1000']['selected'] for p in self.report()['products'] if p['baseline_status']=='REJECTED'))
    def test_safety(self):
        r=self.report(); self.assertEqual((r['orders_placed'],r['emails_sent'],r['network_requests']), (0,0,0)); self.assertFalse(r['purchases_enabled'])
    def test_escape(self):
        self.q['quotes']['SIM-001'][0]['supplier']='<script>bad</script>'; self.assertNotIn('<script>',render(self.report()))
    def test_subcent(self):
        self.q['quotes']['SIM-001'][0]['routes']['FBA']['sample_cost_eur']=15.001; self.assertRaises(ValueError,self.report)
    def test_tie(self):
        q=copy.deepcopy(self.q['quotes']['SIM-001'][0]); q['quote_id']='Q-Z'; self.q['quotes']['SIM-001'].append(q); self.assertEqual(self.row()['plans']['500']['status'],'TIE_REVIEW')
