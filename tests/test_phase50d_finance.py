import copy,json,unittest
from pathlib import Path
from phase50d_finance import build,assess,dec
class FinanceTests(unittest.TestCase):
    def setUp(self):
        self.feed=Path('fixtures/phase50b/feed.json'); self.history=json.loads(Path('fixtures/phase50c/history.json').read_text()); self.f=json.loads(Path('fixtures/phase50d/finance.json').read_text()); self.q=self.f['products']['TEST000001']
    def row(self): return build(self.feed,self.history,self.f)['products'][0]
    def test_base(self):
        r=self.row(); self.assertEqual(r['status'],'SIMULATED_FINANCIAL_SCREEN_PASSED'); self.assertEqual(r['metrics']['unit_profit_eur'],'3.82'); self.assertEqual(r['metrics']['roi'],'0.4323')
    def test_vat(self): self.assertEqual(self.row()['metrics']['output_vat_gbp'],'2.20')
    def test_cash(self): self.assertEqual(self.row()['metrics']['cash_envelope_eur'],'285.66')
    def test_break_even(self): self.assertEqual(self.row()['metrics']['break_even_gross_gbp'],'8.35')
    def test_stress(self): self.assertEqual(self.row()['metrics']['stress']['unit_profit_eur'],'2.02')
    def test_missing(self): del self.q['fx_eur_per_gbp']; self.assertEqual(self.row()['status'],'PENDING_EVIDENCE')
    def test_missing_cost(self): del self.q['costs_ex_vat']['duty']; self.assertEqual(self.row()['missing'],['cost:duty'])
    def test_vat_recovery(self): self.q['input_vat_recoverable_per_unit']='0.61'; self.assertRaises(ValueError,self.row)
    def test_setup_vat(self): self.q['setup_vat_recoverable']='4'; self.assertRaises(ValueError,self.row)
    def test_unknown_tax(self): self.q['tax_treatment']='UNKNOWN'; self.assertEqual(self.row()['status'],'PENDING_EVIDENCE')
    def test_stale(self): self.q['quote_date']='2026-11-01'; self.assertEqual(self.row()['status'],'PENDING_EVIDENCE')
    def test_future(self): self.q['quote_date']='2026-12-02'; self.assertRaises(ValueError,self.row)
    def test_capital(self): self.q['quantity']=1000; self.assertIn('Capital limit',self.row()['reasons'])
    def test_low_profit(self): self.q['gross_price']='8'; self.assertEqual(self.row()['status'],'SIMULATED_FINANCIAL_REJECTED')
    def test_invalid_decimal(self):
        for v in ('NaN','Infinity','-1',True,1.2): self.assertRaises(ValueError,dec,v)
    def test_unknown_identity(self): self.f['products']['UNKNOWN']=copy.deepcopy(self.q); self.assertRaises(ValueError,self.row)
    def test_history_gate(self): self.assertEqual([p['status'] for p in build(self.feed,self.history,self.f)['products'][1:]],['WITHHELD_HISTORY']*3)
    def test_safety(self):
        r=build(self.feed,self.history,self.f); self.assertFalse(r['production_ready']); self.assertFalse(r['purchases_enabled']); self.assertEqual(r['network_requests'],0); self.assertEqual(r['verified_live_opportunities'],0)
    def test_live_rejected(self): self.q['evidence_kind']='LIVE'; self.assertRaises(ValueError,self.row)
    def test_zero_fx(self): self.q['fx_eur_per_gbp']='0'; self.assertRaises(ValueError,self.row)
