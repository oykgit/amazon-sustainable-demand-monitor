import copy
import concurrent.futures
import os
import sqlite3
import tempfile
import unittest
from pathlib import Path
from phase50g_notifications import Ledger, notifications, mock_send, brevo_preview, rehearsal

ROOT=Path(__file__).resolve().parents[1]
class LedgerTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.db=Path(self.tmp.name)/'test.sqlite'; self.conn=sqlite3.connect(self.db); self.addCleanup(self.conn.close)
        self.l=Ledger(self.conn); self.l.init(); self.n=notifications(ROOT)[0]; self.key=self.n['notification_id']
    def test_insert(self): self.assertEqual(self.l.enqueue(self.n),'INSERTED')
    def test_duplicate(self):
        self.l.enqueue(self.n); self.assertEqual(self.l.enqueue(self.n),'DUPLICATE')
    def test_conflict(self):
        self.l.enqueue(self.n); n=copy.deepcopy(self.n); n['payload']['actual_sales']=1
        self.assertEqual(self.l.enqueue(n),'IDENTITY_CONTENT_CONFLICT')
    def test_bad_identity(self):
        n=dict(self.n,notification_id='bad'); self.assertRaises(ValueError,self.l.enqueue,n)
    def test_live_rejected(self): self.assertRaises(ValueError,self.l.enqueue,dict(self.n,delivery_status='LIVE'))
    def test_claim_once(self):
        self.l.enqueue(self.n); self.assertIsNotNone(self.l.claim(self.key)); self.assertIsNone(self.l.claim(self.key))
    def test_persistence(self):
        self.l.enqueue(self.n); self.l.claim(self.key)
        with sqlite3.connect(self.db) as c: self.assertIsNone(Ledger(c).claim(self.key))
    def test_concurrent_claim(self):
        self.l.enqueue(self.n)
        def claim(_):
            with sqlite3.connect(self.db,timeout=10) as c: return Ledger(c).claim(self.key) is not None
        with concurrent.futures.ThreadPoolExecutor(5) as pool: self.assertEqual(sum(pool.map(claim,range(5))),1)
    def test_wrong_token(self):
        self.l.enqueue(self.n); self.l.claim(self.key); self.assertFalse(self.l.finish(self.key,'wrong'))
    def test_acceptance_distinct(self):
        self.l.enqueue(self.n); self.assertEqual(mock_send(self.l,self.key,lambda p,k:'mock-'+k),'MOCK_ACCEPTED'); self.assertEqual(self.l.states()[self.key],'MOCK_ACCEPTED')
    def test_delivery(self):
        self.l.enqueue(self.n); mock_send(self.l,self.key,lambda p,k:'mock-'+k); self.assertTrue(self.l.reconcile_mock_delivery(self.key,'mock-'+self.key)); self.assertFalse(self.l.reconcile_mock_delivery(self.key,'mock-'+self.key))
    def test_mismatch(self): self.assertRaises(ValueError,self.l.reconcile_mock_delivery,self.key,'bad')
    def test_uncertain(self):
        self.l.enqueue(self.n)
        def fail(p,k): raise TimeoutError()
        self.assertEqual(mock_send(self.l,self.key,fail),'REVIEW_REQUIRED'); self.assertEqual(mock_send(self.l,self.key,fail),'NOT_CLAIMED')
    def test_bad_response(self):
        self.l.enqueue(self.n); self.assertEqual(mock_send(self.l,self.key,lambda p,k:'unknown'),'REVIEW_REQUIRED')
    def test_preview(self):
        p=brevo_preview(self.n); self.assertEqual(p['to'],[{'email':'recipient@example.invalid'}]); self.assertIn('SIMULATED',p['textContent'])
    def test_rehearsal(self):
        r=rehearsal(ROOT,Path(self.tmp.name)/'rehearsal.sqlite'); self.assertEqual(r['duplicates_suppressed'],15); self.assertEqual(r['emails_sent'],0); self.assertEqual(r['replay_claims_blocked'],3)

@unittest.skipUnless(os.environ.get('PHASE50G_DISPOSABLE_PG')=='1','Requires disposable hosted PostgreSQL')
class PostgresTests(unittest.TestCase):
    def test_concurrent_claim_and_persistence(self):
        import psycopg2
        # No production URL or credentials are read. Only the CI service is permitted.
        def connect(): return psycopg2.connect(host='127.0.0.1',port=5432,dbname='phase50g_test',user='phase50g_test',password='disposable_ci_only',connect_timeout=5)
        n=notifications(ROOT)[0]; key=n['notification_id']
        with connect() as c:
            l=Ledger(c,True); l.init(); self.assertEqual(l.enqueue(n),'INSERTED'); self.assertEqual(l.enqueue(n),'DUPLICATE')
        def claim(_):
            c=connect()
            try:return Ledger(c,True).claim(key)
            finally:c.close()
        with concurrent.futures.ThreadPoolExecutor(5) as pool: claims=[x for x in pool.map(claim,range(5)) if x]
        self.assertEqual(len(claims),1)
        with connect() as c:
            l=Ledger(c,True); self.assertIsNone(l.claim(key)); self.assertTrue(l.finish(key,claims[0][0],'mock-'+key)); self.assertTrue(l.reconcile_mock_delivery(key,'mock-'+key))
        with connect() as c:self.assertEqual(Ledger(c,True).states()[key],'MOCK_DELIVERED')
