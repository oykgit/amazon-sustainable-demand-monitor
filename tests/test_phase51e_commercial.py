import unittest, datetime as dt, copy
from phase51e_commercial import compare, demo, annual, example, UTC, record, view

class CommercialTests(unittest.TestCase):
    def setUp(self):
        self.now=dt.datetime(2026,12,16,tzinfo=UTC); self.p=example(self.now); self.q=demo(self.now)
    def run_compare(self,b=500): return compare(self.p,self.q,self.now,b)
    def test_generic_budget(self): self.assertEqual(self.run_compare()['preferred_option'],'SIM-A')
    def test_private_label_budget(self): self.assertEqual(self.run_compare(1000)['preferred_option'],'SIM-C')
    def test_reserve(self): self.assertEqual(self.run_compare()['reserve_eur'],'100.00')
    def test_fbm(self): self.assertFalse(self.run_compare()['options'][-1]['budget_eligible'])
    def test_sample(self): self.assertEqual(self.run_compare()['options'][1]['status'],'PENDING_EVIDENCE')
    def test_branded(self): self.assertEqual(self.run_compare()['options'][3]['status'],'REJECTED')
    def test_ingestible(self):
        self.q[0]['classification']='INGESTIBLE'; self.assertEqual(self.run_compare()['options'][0]['status'],'EXCLUDED_INGESTIBLE')
    def test_unknown(self):
        self.q[0]['classification']='UNKNOWN'; self.assertEqual(self.run_compare()['options'][0]['status'],'PENDING_CLASSIFICATION')
    def test_risk(self): self.assertEqual(compare(example(self.now,True),[],self.now,500)['status'],'WITHHELD_HISTORY')
    def test_identity(self):
        self.q[0]['asin']='TEST000009'
        with self.assertRaises(ValueError): self.run_compare()
    def test_duplicate(self):
        self.q.append(copy.deepcopy(self.q[0]))
        with self.assertRaises(ValueError): self.run_compare()
    def test_annual(self): self.assertEqual(self.run_compare()['options'][0]['annual']['scenario_surplus_before_income_tax_eur'],'400.91')
    def test_unsold(self):
        self.q[0]['annual_assumptions']['sold_units']=0; r=self.run_compare()['options'][0]['annual']; self.assertEqual(r['unsold_units'],120); self.assertLess(float(r['scenario_surplus_before_income_tax_eur']),0)
    def test_oversold(self):
        self.q[0]['annual_assumptions']['sold_units']=121
        with self.assertRaises(ValueError): self.run_compare()
    def test_expired(self):
        self.q[0]['quote_date']='2026-12-01'; self.q[0]['valid_until']='2026-12-08'; self.q[0]['quote']['quote_date']='2026-12-01'; self.q[0]['quote']['valid_until']='2026-12-08'; self.q[0]['quote']['financial_quote']['quote_date']='2026-12-01'; self.assertEqual(self.run_compare()['options'][0]['status'],'PENDING_EVIDENCE')
    def test_no_live(self):
        r=self.run_compare(); self.assertFalse(r['commercial_eligible']); self.assertFalse(r['purchases_enabled']); self.assertIsNone(r['options'][0]['annual']['actual_profit_eur'])
    def test_storage(self):
        r=self.run_compare(); e=record(r['asin'],'FINANCE','fixture:test',self.now,self.now+dt.timedelta(days=1),r); self.assertEqual(view(e,self.now)['payload'],r)
    def test_unequal_scenarios(self):
        self.q[0]['annual_assumptions']['sold_units']=119; self.assertIsNone(self.run_compare(1000)['preferred_option'])
    def test_no_live_quote(self):
        self.q[0]['quote']['evidence_kind']='VERIFIED'
        with self.assertRaises(ValueError): self.run_compare()
