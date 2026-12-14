import hashlib, copy, datetime as dt, json, sqlite3, tempfile, unittest
from pathlib import Path
from contextlib import closing
from phase50h_pipeline import previews, run, export, ROOT
from phase50f_dashboard import build
from phase50g_notifications import validate, Ledger, canonical

class PipelineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls): cls.report=build(ROOT,dt.date(2026,12,14))
    def test_cohort(self):
        rows,ns=previews(self.report); self.assertEqual(len(rows),4); self.assertEqual(len(ns),7); self.assertTrue(all(n['key'].startswith('5.0H:') for n in ns))
    def test_expired(self):
        rows,_=previews(self.report); self.assertEqual(rows[0]['expired_preferred_quotes'],['SIM-A','SIM-C']); self.assertFalse(any(r['actionable'] for r in rows))
    def test_valid_identities(self):
        _,ns=previews(self.report); self.assertEqual(len({n['notification_id'] for n in ns}),len(ns)); [validate(n) for n in ns]
    def test_live(self): self.assertRaises(ValueError,previews,dict(self.report,live_authorized=True))
    def test_counter(self): self.assertRaises(ValueError,previews,dict(self.report,emails_sent=1))
    def test_duplicate(self): self.assertRaises(ValueError,previews,dict(self.report,products=self.report['products']*2))
    def test_future(self): self.assertRaises(ValueError,previews,dict(self.report,display_date='2026-11-30'))
    def test_history_bypass(self):
        r=copy.deepcopy(self.report); r['products'][1]['finance']['status']='SIMULATED_FINANCIAL_SCREEN_PASSED'; self.assertRaises(ValueError,previews,r)
    def test_identity(self):
        r=copy.deepcopy(self.report); r['products'][0]['history']['asin']='OTHER'; self.assertRaises(ValueError,previews,r)
    def test_purchase(self):
        r=copy.deepcopy(self.report); r['products'][0]['purchase_authorized']=True; self.assertRaises(ValueError,previews,r)
    def test_count(self):
        r=copy.deepcopy(self.report); r['counts']['discovered_unique']=5; self.assertRaises(ValueError,previews,r)
    def test_run(self):
        with tempfile.TemporaryDirectory() as t:
            path=Path(t)/'db.sqlite'; r,_=run(ROOT,path,dt.date(2026,12,14)); self.assertEqual(r['duplicates_suppressed'],7); self.assertEqual(r['replay_claims_blocked'],3); self.assertEqual(r['activation_status'],'BLOCKED'); self.assertEqual(r['http_rehearsal']['unauthorized'],'403 Forbidden'); self.assertEqual(r['http_rehearsal']['authorized_json'],'200 OK'); self.assertEqual(r['http_rehearsal']['modification'],'405 Method Not Allowed'); self.assertEqual(r['http_rehearsal']['existing_route'],'200 OK')
            with closing(sqlite3.connect(path)) as c:self.assertEqual(Ledger(c).states(),r['ledger_states'])
            self.assertRaises(ValueError,run,ROOT,path,dt.date(2026,12,14))

    def test_export_fingerprints(self):
        with tempfile.TemporaryDirectory() as t:
            out=Path(t); day=dt.date(2026,12,14)
            r=export(ROOT,out,day)
            saved=json.loads((out/'phase50h-report.json').read_text())
            self.assertEqual(saved,r)
            self.assertEqual(saved['dashboard_sha256'],hashlib.sha256((out/'phase50h-dashboard.html').read_bytes()).hexdigest())
            self.assertEqual(saved['dashboard_model_sha256'],hashlib.sha256(canonical(build(ROOT,day)).encode('utf-8')).hexdigest())
            self.assertNotEqual(saved['dashboard_sha256'],saved['dashboard_model_sha256'])
    def test_export_detects_changed_render(self):
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as t:
            out=Path(t)
            with patch('phase50h_pipeline.render',side_effect=['first','different']):
                with self.assertRaisesRegex(RuntimeError,'HTML fingerprint mismatch'):
                    export(ROOT,out,dt.date(2026,12,14))
            self.assertFalse((out/'phase50h-report.json').exists())
