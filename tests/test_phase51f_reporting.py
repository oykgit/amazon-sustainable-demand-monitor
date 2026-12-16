import datetime as dt
import unittest
import tempfile
from pathlib import Path
from phase51f_reporting import build,fixture,render,rehearsal,brevo_preview

class ReportingTests(unittest.TestCase):
    def setUp(self):
        self.now=dt.datetime(2026,12,16,tzinfo=dt.timezone.utc); self.rows=fixture(self.now); self.r=build(self.rows,self.now)
    def test_count(self): self.assertEqual(len(self.r['notifications']),9)
    def test_preference(self): self.assertEqual([x['preferred_simulated_option'] for x in self.r['summary']['candidates']],['SIM-A','SIM-C'])
    def test_periods(self): self.assertEqual([x['period'] for x in self.r['notifications'][:2]],['2026-12-16','2026-W51'])
    def test_expired(self): self.assertEqual(build(self.rows,self.now+dt.timedelta(days=7))['summary']['withheld_records'],2)
    def test_future(self): self.assertEqual(build(self.rows,self.now-dt.timedelta(seconds=1))['summary']['candidates'],[])
    def test_tamper(self): self.rows[0]['payload']+=' '; self.assertRaises(ValueError,build,self.rows,self.now)
    def test_duplicate(self): self.assertRaises(ValueError,build,self.rows+self.rows,self.now)
    def test_unknown(self): self.assertIsNone(self.r['summary']['actual_profit_eur'])
    def test_customer(self): self.assertIsNone(self.r['summary']['candidates'][0]['customer_intelligence']['reviews_analysed'])
    def test_disabled(self): self.assertFalse(self.r['live_enabled']); self.assertEqual(self.r['emails_sent'],0)
    def test_preview(self): self.assertTrue(all(brevo_preview(n)['to'][0]['email'].endswith('.invalid') for n in self.r['notifications']))
    def test_html(self): self.assertIn('SIMULATED / NOT SENT',render(self.r))
    def test_replay(self):
        with tempfile.TemporaryDirectory() as d:
            r=rehearsal(self.r,Path(d)/'db'); self.assertEqual(r['duplicates_suppressed'],9); self.assertTrue(r['replay_claim_blocked'])
    def test_order(self): self.assertEqual(build(list(reversed(self.rows)),self.now),self.r)
    def test_empty(self): self.assertEqual(len(build([],self.now)['notifications']),3)
