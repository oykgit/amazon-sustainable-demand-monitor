import datetime as dt
import json, os, unittest
from pathlib import Path
from unittest.mock import Mock
from concurrent.futures import ThreadPoolExecutor
from phase51c_retrieval import *
from phase51b_research_plan import Campaign
from phase51b_campaign import simulate_job
from phase51b_transport import DDL
from phase51c_assessment import example
NOW=dt.datetime(2027,1,1,tzinfo=dt.timezone.utc)
C=Campaign(NOW,NOW+dt.timedelta(days=30),['101','102'],True)
RAW=Path('fixtures/phase51b/finder.json').read_bytes()
A='TEST000001'
def response(cost=1,rows=None): return json.dumps({'tokensConsumed':cost,'products':[example(NOW)] if rows is None else rows}).encode()
class Unit(unittest.TestCase):
    def test_request(self): self.assertEqual(request_spec([A])['params'],{'domain':2,'asin':A,'history':1,'days':400})
    def test_duplicate(self): self.assertRaises(ValueError,request_spec,[A,A])
    def test_invalid(self): self.assertRaises(ValueError,request_spec,['bad'])
    def test_batch_cap(self): self.assertRaises(ValueError,request_spec,[f'TEST{i:06}' for i in range(11)])
    def test_fingerprint_order(self): self.assertEqual(fp(request_spec([A,'TEST000002'])),fp(request_spec(['TEST000002',A])))
    def test_response(self): self.assertFalse(parse_response(response(),[A],NOW)['assessments'][0]['commercial_eligible'])
    def test_missing(self): self.assertEqual(parse_response(response(rows=[]),[A],NOW)['missing_asins'],[A])
    def test_wrong_identity(self): self.assertRaises(ValueError,parse_response,response(),['TEST000002'],NOW)
    def test_duplicate_response(self): self.assertRaises(ValueError,parse_response,response(rows=[example(NOW),example(NOW)]),[A,'TEST000002'],NOW)
    def test_unknown_cost(self): self.assertRaises(ValueError,parse_response,b'{"products":[]}',[A],NOW)
    def test_live_disabled(self):
        l=Mock(); self.assertEqual(simulate_history(l,C,NOW,response(),simulated=False)['status'],'LIVE_DISABLED'); l.reserve_history.assert_not_called()
    def test_expiry(self):
        l=Mock(); self.assertEqual(simulate_history(l,C,C.end,response())['status'],'EXPIRED'); l.reserve_history.assert_not_called()
    def test_settlement(self):
        l=Mock(); l.reserve_history.return_value={'status':'RESERVED','id':'x','asins':[A]}; self.assertEqual(simulate_history(l,C,NOW,response())['status'],'COMPLETE'); self.assertEqual(l.finish.call_args.args[2],1)
    def test_overrun(self):
        l=Mock(); l.reserve_history.return_value={'status':'RESERVED','id':'x','asins':[A]}; self.assertEqual(simulate_history(l,C,NOW,response(13))['status'],'OVERRUN')
    def test_uncertain(self):
        l=Mock(); l.reserve_history.return_value={'status':'RESERVED','id':'x','asins':[A]}; self.assertEqual(simulate_history(l,C,NOW,b'bad')['status'],'UNCERTAIN')
    def test_balance(self):
        l=Mock(); l.reserve_history.return_value={'status':'RESERVED','id':'x','asins':[A]}; self.assertEqual(simulate_history(l,C,NOW,response(),balance=0)['status'],'BALANCE_BLOCKED')
@unittest.skipUnless(os.environ.get('PHASE51B_TEST_PG')=='1','disposable PostgreSQL required')
class Pg(unittest.TestCase):
    def connect(self):
        import psycopg2
        return psycopg2.connect(host='127.0.0.1',port=5432,dbname='keepatest',user='keepatest',password='keepatest')
    def setUp(self):
        self.conn=self.connect(); self.l=HistoryLedger(self.conn)
        with self.conn,self.conn.cursor() as c: c.execute(DDL); c.execute('TRUNCATE public.keepa_commissioning_requests')
    def tearDown(self): self.conn.close()
    def discover(self): self.assertEqual(simulate_job(self.l,C,NOW,C.plan(NOW)['jobs'][0]['job_id'],RAW)['status'],'COMPLETE')
    def test_empty(self): self.assertEqual(self.l.reserve_history(C,NOW)['status'],'NO_NEW_CANDIDATES')
    def test_shared_budget(self):
        self.discover(); self.assertEqual(simulate_history(self.l,C,NOW,response(rows=[]))['status'],'COMPLETE'); self.assertEqual(self.l.reserve(C,NOW,C.plan(NOW)['jobs'][1]['job_id'])['status'],'BUDGET_BLOCKED')
    def test_persistent_dedup(self):
        self.discover(); self.assertEqual(simulate_history(self.l,C,NOW,response(rows=[]))['status'],'COMPLETE'); n=NOW+dt.timedelta(days=1)
        conn=self.connect()
        try: self.assertEqual(HistoryLedger(conn).reserve_history(C,n)['status'],'NO_NEW_CANDIDATES'); self.assertEqual(len(HistoryLedger(conn).history_catalog(C,n)['missing_asins']),3)
        finally: conn.close()
        self.assertIsNone(self.l.history_catalog(C,C.end)['assessments'])
    def test_concurrent(self):
        self.discover()
        def f(_):
            conn=self.connect()
            try:return HistoryLedger(conn).reserve_history(C,NOW)['status']
            finally:conn.close()
        with ThreadPoolExecutor(max_workers=5) as pool:r=list(pool.map(f,range(5)))
        self.assertEqual(r.count('RESERVED'),1); self.assertEqual(r.count('REVIEW_REQUIRED'),4)
    def test_uncertain_blocks_finder(self):
        self.discover(); self.assertEqual(simulate_history(self.l,C,NOW,b'bad')['status'],'UNCERTAIN'); n=NOW+dt.timedelta(days=1); self.assertEqual(self.l.reserve(C,n,C.plan(n)['jobs'][0]['job_id'])['status'],'REVIEW_REQUIRED')
