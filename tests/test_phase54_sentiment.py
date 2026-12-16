import unittest, copy
from phase54_sentiment import analyse, classify, demo
from phase53_acquisition import demo as acquire
from test_phase52_architecture import fixture
NOW='2026-12-16T12:00:00Z'
class Sentiment(unittest.TestCase):
    def setUp(self): self.rows=acquire()['first']['rows']
    def result(self,rows=None): return analyse(self.rows if rows is None else rows,NOW)
    def test_demo(self): self.assertEqual(demo()['aggregate_topics'],3)
    def test_grip(self): self.assertIn('ERGONOMICS',classify('Comfortable grip'))
    def test_handle(self): self.assertIn('DURABILITY',classify('Weak handle'))
    def test_packaging(self): self.assertEqual(next(f for f in self.result()['findings'] if f['topic']=='Packaging damage')['cause_hypothesis'],'PACKAGING_OR_DELIVERY_UNRESOLVED')
    def test_positive(self): self.assertEqual(next(f for f in self.result()['findings'] if f['topic']=='Comfortable grip')['priority'],'FEATURE_TO_VERIFY')
    def test_unknown(self): self.assertEqual(classify('something'),['UNCLASSIFIED'])
    def test_multi(self): self.assertEqual(classify('recyclable packaging'),['PACKAGING','SUSTAINABILITY'])
    def test_delivery(self): self.assertEqual(classify('late delivery'),['DELIVERY'])
    def test_seller(self): self.assertEqual(classify('seller refund'),['SELLER_SERVICE'])
    def test_safety(self): r=copy.deepcopy(self.rows[1]);r['payload']['topic']='sharp edge';self.assertEqual(self.result([r])['findings'][0]['priority'],'URGENT_SAFETY_REVIEW')
    def test_counts(self): r=self.result();self.assertIsNone(r['actual_reviews']);self.assertIsNone(r['complaint_rates']);self.assertEqual(r['synthetic_review_records'],0)
    def test_duplicate(self): self.assertEqual(self.result(self.rows+self.rows)['duplicate_records_suppressed'],3)
    def test_conflict(self): r=copy.deepcopy(self.rows[0]);r['payload']['mentions']=99;self.assertRaises(ValueError,self.result,self.rows+[r])
    def test_expired(self): r=copy.deepcopy(self.rows[0]);r['expires']=NOW;self.assertRaises(ValueError,self.result,[r])
    def test_live(self): r=copy.deepcopy(self.rows[0]);r['evidence_kind']='LIVE';self.assertRaises(ValueError,self.result,[r])
    def test_review(self): r=fixture();f=self.result([r])['findings'][0];self.assertEqual(f['sentiment_basis'],'STAR_RATING_PROXY');self.assertIsNone(f['topic']);self.assertIsNone(f['mentions'])
    def test_review_duplicate(self): r=fixture();s=copy.deepcopy(r);s['source_id']='review:2';self.assertEqual(self.result([r,s])['possible_duplicate_text_records'],1)
    def test_mixed_rating(self): r=fixture();r['payload']['rating']=3;self.assertEqual(self.result([r])['findings'][0]['sentiment'],'NEUTRAL_OR_MIXED')
    def test_empty(self): self.assertEqual(self.result([])['findings'],[])
    def test_evaluation_pending(self): self.assertIsNone(self.result()['evaluation']['f1'])
    def test_safety_flags(self): r=self.result();self.assertFalse(r['live_enabled']);self.assertFalse(r['production_ready']);self.assertTrue(all(not f['commercial_eligible'] for f in r['findings']))
    def test_order(self): self.assertEqual(self.result()['findings'],self.result(list(reversed(self.rows)))['findings'])
