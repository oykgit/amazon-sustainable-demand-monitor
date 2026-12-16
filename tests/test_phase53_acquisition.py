import unittest,json,tempfile
from pathlib import Path
from phase53_acquisition import *
NOW='2026-12-16T00:00:00Z'
class Acquisition(unittest.TestCase):
    def setUp(self): self.l=Ledger(':memory:')
    def tearDown(self): self.l.close()
    def run_job(self,**kw): return self.l.acquire('TEST000001',True,NOW,fixture(),**kw)
    def test_request(self): self.assertEqual(request('TEST000001',True)['params']['marketplaceId'],MARKET)
    def test_child(self): self.assertRaises(ValueError,request,'TEST000001',False)
    def test_market(self): self.assertRaises(ValueError,request,'TEST000001',True,'IE')
    def test_live(self): self.assertEqual(self.run_job(live=True,authorized=True)['status'],'BLOCKED')
    def test_auth(self): self.assertEqual(self.run_job()['status'],'BLOCKED')
    def test_mapping(self):
        r=self.run_job(authorized=True); self.assertEqual(len(r['rows']),3); self.assertIsNone(r['individual_reviews']); self.assertIsNone(r['rows'][0]['payload']['denominator']); self.assertNotIn('synthetic excerpt',str(r))
    def test_replay(self): self.run_job(authorized=True); self.assertEqual(self.run_job(authorized=True)['status'],'DUPLICATE_BLOCKED')
    def test_no_data(self): self.assertEqual(self.run_job(authorized=True,status=204)['status'],'NO_DATA')
    def test_429(self): self.assertEqual(self.run_job(authorized=True,status=429)['status'],'UNCERTAIN'); self.assertEqual(self.run_job(authorized=True)['status'],'UNCERTAIN_BLOCKED')
    def test_identity(self): self.assertRaises(ValueError,map_topics,request('TEST000002',True),fixture(),NOW)
    def test_size(self): self.assertRaises(ValueError,map_topics,request('TEST000001',True),b'x'*(MAX_BYTES+1),NOW)
    def test_duplicate_topic(self):
        b=json.loads(fixture()); b['topics']['positiveTopics']*=2; self.assertRaises(ValueError,map_topics,request('TEST000001',True),json.dumps(b).encode(),NOW)
    def test_stale(self): self.assertRaises(ValueError,map_topics,request('TEST000001',True),fixture(),'2027-01-15T00:00:00Z')
    def test_budget(self):
        for i in range(1,5):
            a=f'TEST{i:06d}'; self.assertEqual(self.l.acquire(a,True,NOW,fixture(a),authorized=True)['status'],'COMPLETE')
        self.assertEqual(self.l.acquire('TEST000005',True,NOW,fixture('TEST000005'),authorized=True)['status'],'BUDGET_BLOCKED')
    def test_persist(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'ledger'; l=Ledger(p); l.acquire('TEST000001',True,NOW,fixture(),authorized=True); l.close(); l=Ledger(p)
            try: self.assertEqual(l.acquire('TEST000001',True,NOW,fixture(),authorized=True)['status'],'DUPLICATE_BLOCKED')
            finally: l.close()
    def test_demo(self): self.assertEqual(demo()['status'],'OFFLINE_CUSTOMER_ACQUISITION_READY')
