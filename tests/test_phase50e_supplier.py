import copy,json,unittest
from pathlib import Path
from phase50e_supplier import build
class SupplierTests(unittest.TestCase):
    def setUp(self):
        self.feed=Path('fixtures/phase50b/feed.json'); self.h=json.loads(Path('fixtures/phase50c/history.json').read_text()); self.f=json.loads(Path('fixtures/phase50d/finance.json').read_text()); self.s=json.loads(Path('fixtures/phase50e/sourcing.json').read_text()); self.q=self.s['products']['TEST000001']
    def report(self): return build(self.feed,self.h,self.f,self.s)
    def row(self): return self.report()['products'][0]
    def test_budget(self): self.assertEqual(self.row()['preferences'],{'500':'SIM-A','1000':'SIM-C'})
    def test_withheld(self): self.assertEqual([x['status'] for x in self.report()['products'][1:]],['WITHHELD_FINANCE']*3)
    def test_sample(self): self.assertEqual(self.row()['quotes'][1]['status'],'PENDING_EVIDENCE')
    def test_resale(self): self.assertEqual(self.row()['quotes'][3]['status'],'REJECTED')
    def test_moq(self): self.q[0]['moq']=31; self.assertIn('quantity below MOQ',self.row()['quotes'][0]['reasons'])
    def test_stale(self): self.q[0]['valid_until']='2026-11-30'; self.assertIn('fresh quotation',self.row()['quotes'][0]['missing'])
    def test_future(self): self.q[0]['quote_date']='2026-12-02'; self.assertRaises(ValueError,self.row)
    def test_missing_regulatory(self): del self.q[0]['gates']['regulatory_scope']; self.assertIsNone(self.row()['preferences']['500'])
    def test_failed_safety(self): self.q[0]['gates']['product_safety']=False; self.assertEqual(self.row()['quotes'][0]['status'],'REJECTED')
    def test_manufacturing(self): self.q[2]['gates']['manufacturing_capability']=None; self.assertEqual(self.row()['preferences']['1000'],'SIM-A')
    def test_duplicate(self): self.q.append(copy.deepcopy(self.q[0])); self.assertRaises(ValueError,self.row)
    def test_unknown(self): self.s['products']['UNKNOWN']=[]; self.assertRaises(ValueError,self.row)
    def test_live(self): self.q[0]['evidence_kind']='LIVE'; self.assertRaises(ValueError,self.row)
    def test_finance_recomputed(self): self.q[0]['financial_quote']['gross_price']='5'; self.assertEqual(self.row()['quotes'][0]['status'],'REJECTED')
    def test_missing_finance(self): del self.q[0]['financial_quote']; self.assertEqual(self.row()['quotes'][0]['status'],'PENDING_EVIDENCE')
    def test_tie(self): q=copy.deepcopy(self.q[0]); q['quote_id']='SIM-TIE'; self.q.append(q); self.assertIsNone(self.row()['preferences']['500'])
    def test_safety(self): r=self.report(); self.assertFalse(r['production_ready']); self.assertFalse(r['purchases_enabled']); self.assertEqual(r['network_requests'],0); self.assertEqual(r['verified_live_opportunities'],0)
    def test_incomplete(self): self.assertFalse(self.row()['comparison_complete'])
    def test_invalid_gate(self): self.q[0]['gates']['identity']='true'; self.assertRaises(ValueError,self.row)
    def test_provenance(self): del self.q[0]['source_ref']; self.assertRaises(ValueError,self.row)
