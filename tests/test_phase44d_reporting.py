import copy
import json
import unittest
from pathlib import Path
from phase44d_reporting import build_reports, render

class ReportingTests(unittest.TestCase):
    def setUp(self):
        self.inputs=[json.loads(Path(p).read_text()) for p in ('fixtures/phase44b/products.json','fixtures/phase44a/phase43h-operations-report.json','fixtures/phase44c/strategies.json','fixtures/phase44d/health.json')]
    def run_report(self, ledger=None): return build_reports(*self.inputs,ledger)
    def test_summary(self):
        r,l=self.run_report(); self.assertEqual(r['summary']['counts'],{'SIMULATED_QUALIFIED':2,'PENDING_EVIDENCE':1,'REJECTED':4}); self.assertEqual(len(r['summary']['opportunities']),2)
    def test_no_delivery(self):
        r,l=self.run_report(); self.assertFalse(r['email_delivery_enabled']); self.assertEqual(r['emails_sent'],0); self.assertTrue(all(n['delivery_status']=='PREVIEW_ONLY' for n in r['notifications']))
    def test_repeat(self):
        r,l=self.run_report(); s,m=self.run_report(l); self.assertEqual(s['prepared_count'],0); self.assertEqual(s['suppressed_count'],r['prepared_count']); self.assertEqual(l,m)
    def test_next_day_same_week(self):
        self.inputs[3]['report_date']='2026-12-12'; r,l=self.run_report(); self.inputs[3]['report_date']='2026-12-13'; s,m=self.run_report(l); self.assertEqual([n['kind'] for n in s['notifications']],['DAILY_SUMMARY'])
    def test_new_week(self):
        r,l=self.run_report(); self.inputs[3]['report_date']='2026-12-14'; s,m=self.run_report(l); self.assertEqual([n['kind'] for n in s['notifications']],['DAILY_SUMMARY','WEEKLY_SUMMARY'])
    def test_weekly_not_trend(self):
        r,l=self.run_report(); n=next(n for n in r['notifications'] if n['kind']=='WEEKLY_SUMMARY'); self.assertFalse(n['payload']['history_available']); self.assertIsNone(r['summary']['actual_sales'])
    def test_health_change(self):
        r,l=self.run_report(); self.inputs[3]['scheduler_status']='SIMULATED_FAILURE'; s,m=self.run_report(l); self.assertEqual(s['prepared_count'],1); self.assertEqual(s['notifications'][0]['kind'],'SYSTEM_WARNING')
    def test_pending(self):
        r,l=self.run_report(); self.assertTrue(any('Seller count' in g['reason'] for g in r['summary']['evidence_gaps']))
    def test_rejected_not_opportunity(self):
        r,l=self.run_report(); self.assertTrue(all(p['name']!='Food supplement' for p in r['summary']['opportunities']))
    def test_unsafe(self):
        self.inputs[3]['commercial_reporting_enabled']=True
        with self.assertRaises(ValueError): self.run_report()
    def test_unsafe_counter(self):
        self.inputs[3]['network_requests']=1
        with self.assertRaises(ValueError): self.run_report()
    def test_invalid_ledger(self):
        with self.assertRaises(ValueError): self.run_report({'version':1,'mode':'SYNTHETIC_OFFLINE_ONLY','prepared_ids':['bad']})
    def test_deterministic(self): self.assertEqual(self.run_report(),self.run_report())
    def test_html_escape(self):
        r,l=self.run_report(); r['notifications'][0]['subject']='<script>alert(1)</script>'; self.assertNotIn('<script>',render(r)); self.assertIn('&lt;script&gt;',render(r))
    def test_date_gate(self):
        self.inputs[3]['report_date']='2026-11-30'
        with self.assertRaises(ValueError): self.run_report()
    def test_no_live_metrics(self):
        r,l=self.run_report(); self.assertEqual(r['verified_live_opportunities'],0); self.assertIsNone(r['summary']['actual_profit_eur']); self.assertFalse(r['purchases_enabled'])
