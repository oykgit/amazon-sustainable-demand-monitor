import datetime as dt
import json, os, unittest
from pathlib import Path
from unittest.mock import Mock
from concurrent.futures import ThreadPoolExecutor
from phase51b_campaign import *
from phase51b_research_plan import Campaign
from phase51b_transport import DDL
NOW=dt.datetime(2027,1,1,tzinfo=dt.timezone.utc)
C=Campaign(NOW,NOW+dt.timedelta(days=30),['101','102','103'],True)
RAW=Path('fixtures/phase51b/finder.json').read_bytes()
J=C.plan(NOW)['jobs']
class Unit(unittest.TestCase):
    def test_rotation(self):
        a,b=[query_for(C,NOW,j['job_id']) for j in J]; self.assertNotEqual(fingerprint(a),fingerprint(b)); self.assertEqual(a['rootCategory'],['101']); self.assertEqual(a['perPage'],50); self.assertFalse(a['isHazMat'])
    def test_next_day(self):
        n=NOW+dt.timedelta(days=1); self.assertEqual(query_for(C,n,C.plan(n)['jobs'][1]['job_id'])['page'],1)
    def test_wrong_job(self): self.assertRaises(ValueError,query_for,C,NOW,'fake')
    def test_expired(self): self.assertRaisesRegex(ValueError,'EXPIRED',query_for,C,C.end,J[0]['job_id'])
    def test_not_started(self): self.assertRaisesRegex(ValueError,'NOT_STARTED',query_for,C,NOW-dt.timedelta(seconds=1),J[0]['job_id'])
    def test_live_disabled(self):
        l=Mock(); self.assertEqual(simulate_job(l,C,NOW,J[0]['job_id'],RAW,simulated=False)['status'],'LIVE_DISABLED'); l.reserve.assert_not_called()
    def test_success(self):
        l=Mock(); l.reserve.return_value={'status':'RESERVED','id':'x','query':query_for(C,NOW,J[0]['job_id'])}; self.assertEqual(simulate_job(l,C,NOW,J[0]['job_id'],RAW)['status'],'COMPLETE'); self.assertEqual(l.finish.call_args.args[2],11)
    def test_uncertain(self):
        l=Mock(); l.reserve.return_value={'status':'RESERVED','id':'x'}; self.assertEqual(simulate_job(l,C,NOW,J[0]['job_id'],b'bad')['status'],'UNCERTAIN')
    def test_overrun(self):
        l=Mock(); l.reserve.return_value={'status':'RESERVED','id':'x'}; r=json.loads(RAW); r['tokensConsumed']=13; self.assertEqual(simulate_job(l,C,NOW,J[0]['job_id'],json.dumps(r).encode())['status'],'OVERRUN')
    def test_balance(self):
        l=Mock(); l.reserve.return_value={'status':'RESERVED','id':'x'}; self.assertEqual(simulate_job(l,C,NOW,J[0]['job_id'],RAW,balance=1)['status'],'BALANCE_BLOCKED')
@unittest.skipUnless(os.environ.get('PHASE51B_TEST_PG')=='1','disposable PostgreSQL required')
class Pg(unittest.TestCase):
    def connect(self):
        import psycopg2
        return psycopg2.connect(host='127.0.0.1',port=5432,dbname='keepatest',user='keepatest',password='keepatest')
    def setUp(self):
        self.conn=self.connect()
        with self.conn,self.conn.cursor() as c: c.execute(DDL); c.execute('TRUNCATE public.keepa_commissioning_requests')
        self.l=CampaignLedger(self.conn)
    def tearDown(self): self.conn.close()
    def test_two_rotated_jobs_and_duplicate(self):
        for j in J: self.assertEqual(simulate_job(self.l,C,NOW,j['job_id'],RAW)['status'],'COMPLETE')
        self.assertEqual(simulate_job(self.l,C,NOW,J[0]['job_id'],RAW)['status'],'DUPLICATE_BLOCKED')
    def test_cross_day_catalog(self):
        simulate_job(self.l,C,NOW,J[0]['job_id'],RAW); n=NOW+dt.timedelta(days=1); simulate_job(self.l,C,n,C.plan(n)['jobs'][0]['job_id'],RAW)
        conn=self.connect()
        try: self.assertEqual(CampaignLedger(conn).catalog(C,n)['unique_asins'],3)
        finally: conn.close()
        self.assertIsNone(self.l.catalog(C,C.end)['candidates'])
    def test_concurrent(self):
        def f(_):
            conn=self.connect()
            try: return CampaignLedger(conn).reserve(C,NOW,J[0]['job_id'])['status']
            finally: conn.close()
        with ThreadPoolExecutor(max_workers=5) as pool: r=list(pool.map(f,range(5)))
        self.assertEqual(r.count('RESERVED'),1); self.assertEqual(r.count('REVIEW_REQUIRED'),4)
    def test_uncertain_blocks_next_day(self):
        simulate_job(self.l,C,NOW,J[0]['job_id'],b'bad'); n=NOW+dt.timedelta(days=1); self.assertEqual(self.l.reserve(C,n,C.plan(n)['jobs'][0]['job_id'])['status'],'REVIEW_REQUIRED')
    def test_shared_budget(self):
        for j in J: simulate_job(self.l,C,NOW,j['job_id'],RAW)
        self.assertEqual(PgLedger(self.conn).claim(NOW)['status'],'BUDGET_BLOCKED')
