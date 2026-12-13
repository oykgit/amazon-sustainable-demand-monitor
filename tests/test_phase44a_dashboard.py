import copy
import json
from pathlib import Path
import unittest
from phase44a_dashboard import build_dashboard, render_dashboard, FALSE_FLAGS, ZERO_FLAGS

class DashboardTests(unittest.TestCase):
    def setUp(self):
        self.source=json.loads((Path(__file__).resolve().parents[1]/'fixtures/phase44a/phase43h-operations-report.json').read_text())
    def test_adapter(self):
        result=build_dashboard(self.source)
        self.assertEqual(len(result['modules']),7)
        self.assertEqual(result['modules'][0]['fixture_counts']['OFFLINE_ELIGIBLE'],12)
        self.assertEqual(result['opportunities'],[])
        self.assertTrue(all(x['value'] is None for x in result['commercial_metrics'].values()))
        self.assertFalse(result['production_ready'])
    def test_no_mutation(self):
        original=copy.deepcopy(self.source); build_dashboard(self.source); self.assertEqual(original,self.source)
    def test_flags(self):
        for k in FALSE_FLAGS:
            with self.subTest(k=k):
                x=copy.deepcopy(self.source); x[k]=True
                with self.assertRaises(ValueError): build_dashboard(x)
    def test_missing_flags(self):
        for k in FALSE_FLAGS+ZERO_FLAGS:
            with self.subTest(k=k):
                x=copy.deepcopy(self.source); del x[k]
                with self.assertRaises(ValueError): build_dashboard(x)
    def test_counters(self):
        for k in ZERO_FLAGS:
            for v in (1,False,-1,'0'):
                with self.subTest(k=k,v=v):
                    x=copy.deepcopy(self.source); x[k]=v
                    with self.assertRaises(ValueError): build_dashboard(x)
    def test_modes(self):
        self.source['mode']='LIVE'; self.assertRaises(ValueError,build_dashboard,self.source)
    def test_duplicate(self):
        self.source['fixture_summaries'].append(self.source['fixture_summaries'][0]); self.assertRaises(ValueError,build_dashboard,self.source)
    def test_missing_phase(self):
        self.source['fixture_summaries'].pop(); self.assertRaises(ValueError,build_dashboard,self.source)
    def test_negative_counts(self):
        self.source['fixture_summaries'][0]['counts']['OFFLINE_ELIGIBLE']=-1; self.assertRaises(ValueError,build_dashboard,self.source)
    def test_bool_counts(self):
        self.source['fixture_summaries'][0]['counts']['OFFLINE_ELIGIBLE']=True; self.assertRaises(ValueError,build_dashboard,self.source)
    def test_bad_gates(self):
        self.source['remaining_gates']=[None]; self.assertRaises(ValueError,build_dashboard,self.source)
    def test_html(self):
        h=render_dashboard(build_dashboard(self.source)); self.assertIn('SIMULATED ONLY',h); self.assertIn('Unavailable',h); self.assertNotIn('<script',h)
    def test_escape(self):
        self.source['fixture_summaries'][0]['counts']['<script>alert(1)</script>']=1
        h=render_dashboard(build_dashboard(self.source)); self.assertNotIn('<script>',h); self.assertIn('&lt;script&gt;',h)
    def test_source_labels(self):
        self.assertTrue(all(x['evidence_kind']=='SIMULATED' and x['collected_at'] is None for x in build_dashboard(self.source)['modules']))
