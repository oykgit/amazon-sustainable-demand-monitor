import datetime as dt
import tempfile
import unittest
from pathlib import Path
from phase51b_research_plan import Campaign,Catalog,value_assessment,demo,UTC

class PlanTests(unittest.TestCase):
    def setUp(self):
        self.start=dt.datetime(2027,1,1,tzinfo=UTC); self.end=self.start+dt.timedelta(days=30)
        self.c=Campaign(self.start,self.end,['1','2','3'],True)
    def test_missing_auth(self): self.assertEqual(Campaign(self.start,self.end,['1']).plan(self.start)['status'],'AUTHORIZATION_MISSING')
    def test_before(self): self.assertEqual(self.c.plan(self.start-dt.timedelta(seconds=1))['status'],'NOT_STARTED')
    def test_expiry(self): self.assertEqual(self.c.plan(self.end)['jobs'],[])
    def test_last_second(self): self.assertEqual(len(self.c.plan(self.end-dt.timedelta(seconds=1))['jobs']),2)
    def test_rotation(self): self.assertEqual([x['category_id'] for x in self.c.plan(self.start+dt.timedelta(days=1))['jobs']],['3','1'])
    def test_pages(self): self.assertEqual(self.c.plan(self.start+dt.timedelta(days=1))['jobs'][1]['page'],1)
    def test_budget(self): self.assertEqual(sum(j['reserved_tokens'] for j in self.c.plan(self.start)['jobs']),24)
    def test_naive(self):
        with self.assertRaises(ValueError): self.c.plan(dt.datetime(2027,1,1))
    def test_invalid_window(self):
        with self.assertRaises(ValueError): Campaign(self.start,self.start,['1'])
    def test_duplicate_categories(self):
        with self.assertRaises(ValueError): Campaign(self.start,self.end,['1','1'])
    def test_bad_category(self):
        with self.assertRaises(ValueError): Campaign(self.start,self.end,['food'])
    def test_timezone(self): self.assertEqual(self.c.plan(self.start.astimezone(dt.timezone(dt.timedelta(hours=3)))),self.c.plan(self.start))
    def test_value(self): self.assertEqual(value_assessment(4900,350)['break_even_units'],14)
    def test_unknown_profit(self): self.assertIsNone(value_assessment(4900,350)['realized_profit_cents'])
    def test_no_auto_renewal(self): self.assertEqual(value_assessment(4900,350,10000)['renewal_decision'],'REVIEW_REQUIRED')
    def test_bad_cost(self):
        with self.assertRaises(ValueError): value_assessment(4900,0)
    def test_catalog(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'c.sqlite'; raw=Path('fixtures/phase51b/finder.json').read_bytes(); a=Catalog(path)
            self.assertEqual(a.ingest(raw,self.start)['new'],3); a.close(); a=Catalog(path)
            self.assertEqual(a.ingest(raw,self.start+dt.timedelta(days=1))['already_known'],3)
            self.assertTrue(all(x['freshness']=='STALE' and not x['commercial_eligible'] for x in a.report(self.start+dt.timedelta(days=2),self.c)['candidates']))
            self.assertIsNone(a.report(self.end,self.c)['candidates']); self.assertEqual(len(a.report(self.end,self.c,True)['candidates']),3); a.close()
    def test_demo(self):
        r=demo(); self.assertEqual(r['unique_jobs'],60); self.assertEqual(r['planned_finder_token_reservations'],720); self.assertFalse(r['live_enabled']); self.assertEqual(r['provider_requests'],0)
