import datetime as dt
import json
import sqlite3
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch
import phase51b_budget as b

NOW=dt.datetime(2026,12,15,8,tzinfo=dt.timezone.utc)
RAW=Path('fixtures/phase51b/finder.json').read_bytes()
class BudgetTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.path=Path(self.tmp.name)/'ledger.db'; self.l=b.Ledger(self.path)
    def tearDown(self): self.l.close(); self.tmp.cleanup()
    def complete(self):
        c=self.l.claim(NOW); self.assertEqual(self.l.settle(c['id'],RAW),'COMPLETE'); return c
    def test_claim(self): self.assertEqual(self.l.claim(NOW)['status'],'RESERVED')
    def test_claim_blocks_replay(self): self.l.claim(NOW); self.assertEqual(self.l.claim(NOW)['status'],'REVIEW_REQUIRED')
    def test_cache(self): self.complete(); self.assertEqual(self.l.claim(NOW)['status'],'CACHE_HIT')
    def test_cache_withholds(self):
        self.complete(); self.assertTrue(all(not p['commercial_eligible'] for p in self.l.claim(NOW)['payload']['products']))
    def test_reopen(self):
        self.complete(); other=b.Ledger(self.path)
        try: self.assertEqual(other.claim(NOW)['status'],'CACHE_HIT')
        finally: other.close()
    def test_rollover(self): self.complete(); self.assertEqual(self.l.claim(NOW+dt.timedelta(days=1))['status'],'RESERVED')
    def test_midnight_cache(self): self.complete(); self.assertEqual(self.l.claim(NOW+dt.timedelta(hours=18))['status'],'CACHE_HIT')
    def test_uncertain_cross_day(self): self.l.claim(NOW); self.assertEqual(self.l.claim(NOW+dt.timedelta(days=2))['status'],'REVIEW_REQUIRED')
    def test_invalid_response(self):
        c=self.l.claim(NOW); self.assertEqual(self.l.settle(c['id'],b'bad'),'UNCERTAIN'); self.assertEqual(self.l.claim(NOW)['status'],'REVIEW_REQUIRED')
    def test_unknown_cost(self):
        c=self.l.claim(NOW); data=json.loads(RAW); del data['tokensConsumed']; self.assertEqual(self.l.settle(c['id'],json.dumps(data).encode()),'UNCERTAIN')
    def test_overrun(self):
        c=self.l.claim(NOW); data=json.loads(RAW); data['tokensConsumed']=99; self.assertEqual(self.l.settle(c['id'],json.dumps(data).encode()),'OVERRUN'); self.assertEqual(self.l.usage()[0]['charged_budget_tokens'],99); self.assertEqual(self.l.claim(NOW+dt.timedelta(days=1))['status'],'REVIEW_REQUIRED')
    def test_settlement_once(self): c=self.complete(); self.assertEqual(self.l.settle(c['id'],RAW),'SETTLEMENT_BLOCKED')
    def test_unknown_id(self): self.assertEqual(self.l.settle('nonexistent',RAW),'SETTLEMENT_BLOCKED')
    def test_usage(self): self.complete(); self.assertEqual(self.l.usage()[0]['reported_tokens_known'],11); self.assertEqual(self.l.usage()[0]['charged_budget_tokens'],12)
    def test_unknown_usage(self): self.l.claim(NOW); self.assertEqual(self.l.usage()[0]['unknown_cost_requests'],1); self.assertIsNone(self.l.usage()[0]['reported_tokens_known'])
    def test_naive_date(self):
        with self.assertRaises(ValueError): self.l.claim(NOW.replace(tzinfo=None))
    def test_request_ceiling(self):
        with patch.object(b,'MAX_CALLS',0): self.assertEqual(self.l.claim(NOW)['status'],'BUDGET_BLOCKED')
    def test_token_ceiling(self):
        with patch.object(b,'MAX_TOKENS',11): self.assertEqual(self.l.claim(NOW)['status'],'BUDGET_BLOCKED')
    def test_concurrent(self):
        def attempt(_):
            l=b.Ledger(self.path)
            try:return l.claim(NOW)['status']
            finally:l.close()
        with ThreadPoolExecutor(max_workers=5) as pool: results=list(pool.map(attempt,range(5)))
        self.assertEqual(results.count('RESERVED'),1); self.assertEqual(results.count('REVIEW_REQUIRED'),4)
    def test_demo(self): self.assertEqual(b.demo()['actual_network_requests'],0); self.assertEqual(b.demo()['replay'],'CACHE_HIT')
if __name__=='__main__': unittest.main()
