import datetime as dt
import os
import unittest
from pathlib import Path
from phase51d_storage import record,view,OfflineStore,UTC
NOW=dt.datetime(2026,12,16,tzinfo=UTC)
END=NOW+dt.timedelta(days=1)
P={'asin':'TEST000001','marketplace':'UK','evidence_kind':'SIMULATED','commercial_eligible':False,'actual_sales':None}
def make(**kw):
    args=dict(asin=P['asin'],kind='HISTORY',source_ref='fixture:1',collected=NOW,expires=END,payload=P)
    args.update(kw); return record(**args)
class Contract(unittest.TestCase):
    def test_roundtrip(self): self.assertEqual(view(make(),NOW)['payload'],P)
    def test_expired(self): self.assertIsNone(view(make(),END)['payload'])
    def test_future(self): self.assertIsNone(view(make(),NOW-dt.timedelta(seconds=1))['payload'])
    def test_deterministic(self): self.assertEqual(make(),make())
    def test_bad_asin(self):
        with self.assertRaises(ValueError): make(asin='bad')
    def test_kind(self):
        with self.assertRaises(ValueError): make(kind='UNKNOWN')
    def test_live(self):
        with self.assertRaises(ValueError): make(payload=dict(P,evidence_kind='VERIFIED'))
    def test_eligible(self):
        with self.assertRaises(ValueError): make(payload=dict(P,commercial_eligible=True))
    def test_mismatch(self):
        with self.assertRaises(ValueError): make(payload=dict(P,asin='TEST000002'))
    def test_naive(self):
        with self.assertRaises(ValueError): make(collected=NOW.replace(tzinfo=None))
    def test_bad_expiry(self):
        with self.assertRaises(ValueError): make(expires=NOW)
    def test_tampering(self):
        r=make(); r['payload']='{}'
        with self.assertRaises(ValueError): view(r,NOW)
    def test_source(self):
        with self.assertRaises(ValueError): make(source_ref='https://secret.example')
    def test_nonfinite(self):
        with self.assertRaises(ValueError): make(payload=dict(P,price=float('nan')))
@unittest.skipUnless(os.getenv('PHASE51D_TEST_PG')=='1','disposable PostgreSQL required')
class Pg(unittest.TestCase):
    def setUp(self):
        import psycopg2
        self.conn=psycopg2.connect(host='127.0.0.1',port=5432,dbname='keepatest',user='keepatest',password='keepatest',connect_timeout=5)
        self.store=OfflineStore(self.conn)
        with self.conn,self.conn.cursor() as c:
            c.execute('DROP TABLE IF EXISTS public.phase51d_evidence')
            c.execute(Path('migrations/phase51d_evidence.sql').read_text())
    def tearDown(self): self.conn.close()
    def put(self,p=P): return self.store.put(P['asin'],'HISTORY','fixture:1',NOW,END,p)
    def test_insert_read(self):
        self.assertEqual(self.put(),'INSERTED'); self.assertEqual(self.store.read(P['asin'],NOW)[0]['payload'],P)
    def test_duplicate(self):
        self.put(); self.assertEqual(self.put(),'ALREADY_STORED'); self.assertEqual(len(self.store.read(P['asin'],NOW)),1)
    def test_conflict(self):
        self.put()
        with self.assertRaises(ValueError): self.put(dict(P,actual_sales=1))
    def test_expiry(self):
        self.put(); self.assertIsNone(self.store.read(P['asin'],END)[0]['payload'])
    def test_constraint(self):
        self.put()
        with self.assertRaises(Exception):
            with self.conn,self.conn.cursor() as c: c.execute("UPDATE public.phase51d_evidence SET payload='{}'")
