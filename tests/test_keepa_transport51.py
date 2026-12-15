import datetime as dt
import json, os, unittest
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import Mock, patch
from phase51b_transport import *
NOW=dt.datetime(2026,12,15,8,tzinfo=dt.timezone.utc)
RAW=Path('fixtures/phase51b/finder.json').read_bytes()
class TransportTests(unittest.TestCase):
    def run_case(self,balance=30,raw=RAW):
        ledger=Mock(); ledger.claim.return_value={'status':'RESERVED','id':'x'}
        req=Mock(side_effect=[json.dumps({'tokensLeft':balance,'tokensConsumed':0}).encode(),raw]); result=commission(ledger,'fake',NOW,req)
        return result,ledger,req
    def test_disabled(self):
        l=Mock(); r=Mock(); self.assertEqual(commission(l,'key',NOW,r,simulated=False)['status'],'LIVE_DISABLED'); l.claim.assert_not_called(); r.assert_not_called()
    def test_real_transport_blocked(self):
        l=Mock(); self.assertEqual(commission(l,'key',NOW,https_request)['status'],'LIVE_DISABLED'); l.claim.assert_not_called()
    def test_success(self):
        r,l,q=self.run_case(); self.assertEqual(r['status'],'COMPLETE'); self.assertEqual(q.call_count,2); self.assertEqual(r['reported_simulated_tokens'],11)
    def test_low_balance(self):
        r,l,q=self.run_case(1); self.assertEqual(r['status'],'BALANCE_BLOCKED'); self.assertEqual(q.call_count,1)
    def test_malformed(self): self.assertEqual(self.run_case(raw=b'bad')[0]['status'],'UNCERTAIN')
    def test_overrun(self):
        data=json.loads(RAW); data['tokensConsumed']=13; self.assertEqual(self.run_case(raw=json.dumps(data).encode())[0]['status'],'OVERRUN')
    def test_timeout(self):
        r,l,q=self.run_case(raw=TimeoutError()); self.assertEqual(r['status'],'UNCERTAIN'); self.assertEqual(q.call_count,2)
    def test_cache(self):
        l=Mock(); l.claim.return_value={'status':'CACHE_HIT'}; q=Mock(); self.assertEqual(commission(l,'key',NOW,q)['status'],'CACHE_HIT'); q.assert_not_called()
    def test_transport(self):
        with patch('urllib.request.build_opener') as build:
            resp=build.return_value.open.return_value.__enter__.return_value; resp.status=200; resp.read.return_value=b'{}'
            self.assertEqual(https_request('fake','query'),b'{}'); req=build.return_value.open.call_args.args[0]; self.assertEqual(req.full_url,'https://api.keepa.com/query?key=fake&domain=2'); self.assertEqual(json.loads(req.data),selection()); self.assertEqual(build.return_value.open.call_args.kwargs['timeout'],15)
    def test_redacted_error(self):
        with patch('urllib.request.build_opener') as b:
            b.return_value.open.side_effect=RuntimeError('secret in URL'); self.assertRaisesRegex(RuntimeError,'^PROVIDER_REQUEST_FAILED$',https_request,'fake','token')
    def test_oversize(self):
        with patch('urllib.request.build_opener') as b:
            resp=b.return_value.open.return_value.__enter__.return_value; resp.status=200; resp.read.return_value=b'x'*(MAX_BYTES+1); self.assertRaises(RuntimeError,https_request,'fake','token')

@unittest.skipUnless(os.environ.get('PHASE51B_TEST_PG')=='1','disposable PostgreSQL required')
class PgTests(unittest.TestCase):
    def connect(self):
        import psycopg2
        return psycopg2.connect(host='127.0.0.1',port=5432,dbname='keepatest',user='keepatest',password='keepatest')
    def setUp(self):
        self.conn=self.connect()
        with self.conn,self.conn.cursor() as c: c.execute(DDL); c.execute('TRUNCATE keepa_commissioning_requests')
        self.ledger=PgLedger(self.conn)
    def tearDown(self): self.conn.close()
    def test_concurrent(self):
        def claim(_):
            conn=self.connect()
            try: return PgLedger(conn).claim(NOW)['status']
            finally: conn.close()
        with ThreadPoolExecutor(max_workers=5) as pool: results=list(pool.map(claim,range(5)))
        self.assertEqual(results.count('RESERVED'),1); self.assertEqual(results.count('REVIEW_REQUIRED'),4)
    def test_persistence(self):
        eid=self.ledger.claim(NOW)['id']; self.ledger.finish(eid,'COMPLETE',11,{'test':True}); conn=self.connect()
        try: self.assertEqual(PgLedger(conn).claim(NOW)['status'],'CACHE_HIT')
        finally: conn.close()
    def test_uncertain_next_day(self):
        eid=self.ledger.claim(NOW)['id']; self.ledger.finish(eid,'UNCERTAIN'); self.assertEqual(self.ledger.claim(NOW+dt.timedelta(days=1))['status'],'REVIEW_REQUIRED')
    def test_duplicate_settlement(self):
        eid=self.ledger.claim(NOW)['id']; self.ledger.finish(eid,'BALANCE_BLOCKED',0); self.assertRaises(RuntimeError,self.ledger.finish,eid,'COMPLETE',11); self.assertEqual(self.ledger.claim(NOW)['status'],'DUPLICATE_BLOCKED')
