import copy
import unittest
from phase44f_dashboard import load_inputs, build_unified, validate, render

class ConsolidationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report=build_unified(*load_inputs())
    def stages(self):
        return copy.deepcopy(list(self.report['stages'].values()))
    def test_ready(self):
        self.assertEqual(self.report['status'],'OFFLINE_CONSOLIDATED_DASHBOARD_READY')
        self.assertEqual(len(self.report['input_sha256']),5)
    def test_replay(self):
        self.assertEqual(self.report['duplicate_replay'],{'prepared':0,'suppressed':15})
    def test_safety(self):
        s=self.stages(); s[3]['live_authorized']=True
        with self.assertRaises(ValueError): validate(s)
    def test_counter(self):
        s=self.stages(); s[4]['network_requests']=1
        with self.assertRaises(ValueError): validate(s)
    def test_date(self):
        s=self.stages(); s[2]['as_of']='2020-01-01'
        with self.assertRaises(ValueError): validate(s)
    def test_product_coverage(self):
        s=self.stages(); s[2]['products'].pop()
        with self.assertRaises(ValueError): validate(s)
    def test_duplicate(self):
        s=self.stages(); s[4]['products'].append(s[4]['products'][0])
        with self.assertRaises(ValueError): validate(s)
    def test_baseline(self):
        s=self.stages(); s[2]['products'][0]['baseline_status']='BAD'
        with self.assertRaises(ValueError): validate(s)
    def test_count(self):
        s=self.stages(); s[1]['counts']['REJECTED']+=1
        with self.assertRaises(ValueError): validate(s)
    def test_delivery(self):
        s=self.stages(); s[3]['notifications'][0]['delivery_status']='SENT'
        with self.assertRaises(ValueError): validate(s)
    def test_notification_duplicate(self):
        s=self.stages(); s[3]['notifications'][1]['notification_id']=s[3]['notifications'][0]['notification_id']
        with self.assertRaises(ValueError): validate(s)
    def test_actual_sales(self):
        s=self.stages(); s[3]['summary']['actual_sales']=0
        with self.assertRaises(ValueError): validate(s)
    def test_reserve(self):
        s=self.stages(); s[4]['allocations']['500']['reserve_eur']=0
        with self.assertRaises(ValueError): validate(s)
    def test_allocation_cost(self):
        s=self.stages(); s[4]['allocations']['1000']['allocated_eur']=1
        with self.assertRaises(ValueError): validate(s)
    def test_launch_strategy(self):
        s=self.stages(); s[4]['products'][0]['plans']['500']['preferred_strategy']='INVALID'
        with self.assertRaises(ValueError): validate(s)
    def test_html_escape(self):
        r=copy.deepcopy(self.report); r['stages']['B']['products'][0]['name']='<script>alert(1)</script>'
        self.assertNotIn('<script>',render(r)); self.assertIn('&lt;script&gt;',render(r))
    def test_render_sections(self):
        page=render(self.report)
        for k in ('summary','products','capital','reporting','health'): self.assertIn(f'id="{k}"',page)
        self.assertIn('SYNTHETIC OFFLINE ONLY',page)
