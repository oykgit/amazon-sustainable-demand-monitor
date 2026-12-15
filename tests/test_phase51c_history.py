import unittest,datetime as dt
from phase51c_history import *
class History(unittest.TestCase):
    def setUp(self): self.now=dt.datetime(2026,12,15,tzinfo=UTC); self.p={'asin':'TEST000001','domainId':2,'csv':[None]*12}
    def test_months(self): self.assertEqual([x[0].isoformat() for x in months(self.now)][::11],['2025-12-01','2026-11-01'])
    def test_empty(self): self.assertIsNone(assess(self.p,self.now)['actual_sales'])
    def test_pending(self): self.assertFalse(assess(self.p,self.now)['commercial_eligible'])
    def test_domain(self):
        self.p['domainId']=1
        with self.assertRaises(ValueError): assess(self.p,self.now)
    def test_odd(self):
        with self.assertRaises(ValueError): parse_pairs([1],self.now)
    def test_future(self):
        with self.assertRaises(ValueError): parse_pairs([49999999,2],self.now)
    def test_order(self):
        with self.assertRaises(ValueError): parse_pairs([2,4,1,5],self.now)
    def test_missing(self): self.assertEqual(parse_pairs(None,self.now),[])
    def test_sentinel(self):
        s,e=months(self.now)[0]; t=dt.datetime.combine(s,dt.time(),UTC)
        self.assertIsNone(summarize([(t,-1)],s,e)['median_observed'])
    def test_no_interpolation(self):
        s,e=months(self.now)[0]; t=dt.datetime.combine(s,dt.time(),UTC)-dt.timedelta(days=1)
        self.assertEqual(summarize([(t,10)],s,e)['points'],0)
    def test_offer_not_seller(self): self.assertIsNone(assess(self.p,self.now)['unique_sellers'])
    def test_rank_not_units(self): self.assertTrue(all(r['actual_units'] is None for r in assess(self.p,self.now)['months']))
    def test_current_month_excluded(self):
        s,e=months(self.now)[-1]; self.assertEqual(summarize([(self.now,10)],s,e)['points'],0)
    def test_zero_offers(self):
        s,e=months(self.now)[0]; t=dt.datetime.combine(s,dt.time(),UTC)
        self.assertEqual(summarize([(t,0)],s,e,0)['median_observed'],0)
    def test_bool(self):
        with self.assertRaises(ValueError): parse_pairs([1,True],self.now)
