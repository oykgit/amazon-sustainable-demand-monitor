import copy, datetime as dt, json, unittest
from wsgiref.util import setup_testing_defaults
from phase50f_dashboard import build, render, mount, PREFIX, validate, ROOT, PATHS
from phase50b_discovery import run
from phase50c_history import build as hb
from phase50d_finance import build as fb
from phase50e_supplier import build as sb

class DashboardTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.r=build(today=dt.date(2026,12,14))
        feed=ROOT/PATHS[0]; h,f,s=[json.loads((ROOT/p).read_bytes()) for p in PATHS[1:]]
        cls.stages=[run('offline',feed,{}),hb(feed,h),fb(feed,h,f),sb(feed,h,f,s)]
    def request(self,app,path=PREFIX,method='GET',authorized=True):
        env={};setup_testing_defaults(env);env.update(PATH_INFO=path,REQUEST_METHOD=method,authorized=authorized)
        captured=[]
        body=b''.join(app(env,lambda status,headers:captured.append((status,dict(headers)))))
        return *captured[0],body
    def base(self,env,start):
        start('200 OK',[('Content-Type','text/plain')]);return [b'original']
    def mounted(self):return mount(self.base,self.r,enabled=True,authorize=lambda env:env['authorized'])
    def test_counts(self):self.assertEqual(self.r['counts'],dict(discovered_unique=4,history_passed=1,finance_passed=1))
    def test_missing_live_values(self):
        self.assertIsNone(self.r['actual_sales']);self.assertIsNone(self.r['actual_profit_eur']);self.assertFalse(self.r['render_deployed'])
    def test_stale_quotes(self):self.assertTrue(all(q['current_date_validity']=='EXPIRED' for p in self.r['products'] for q in p['sourcing']['quotes']))
    def test_cohorts_not_combined(self):self.assertIn('separate Phase 4.4 fixture cohort',render(self.r))
    def test_live_stage_rejected(self):
        stages=copy.deepcopy(self.stages);stages[0]['mode']='live'
        with self.assertRaises(ValueError):validate(stages)
    def test_missing_product(self):
        stages=copy.deepcopy(self.stages);stages[2]['products'].pop()
        with self.assertRaises(ValueError):validate(stages)
    def test_exclusion_bypass(self):
        stages=copy.deepcopy(self.stages);stages[2]['products'][1]['status']='SIMULATED_FINANCIAL_SCREEN_PASSED'
        with self.assertRaises(ValueError):validate(stages)
    def test_unsafe_flag(self):
        stages=copy.deepcopy(self.stages);stages[3]['purchases_enabled']=True
        with self.assertRaises(ValueError):validate(stages)
    def test_html_escape(self):
        r=copy.deepcopy(self.r);r['products'][0]['title']='<script>alert(1)</script>'
        self.assertNotIn('<script>',render(r));self.assertIn('&lt;script&gt;',render(r))
    def test_disabled_default(self):self.assertEqual(self.request(mount(self.base,self.r))[2],b'original')
    def test_existing_route(self):self.assertEqual(self.request(self.mounted(),'/health')[2],b'original')
    def test_auth_required(self):
        with self.assertRaises(ValueError):mount(self.base,self.r,enabled=True)
    def test_unauthorized(self):self.assertEqual(self.request(self.mounted(),authorized=False)[0],'403 Forbidden')
    def test_authorizer_error(self):
        def fail(env):raise RuntimeError('internal')
        self.assertEqual(self.request(mount(self.base,self.r,enabled=True,authorize=fail))[0],'403 Forbidden')
    def test_get_headers(self):
        status,headers,body=self.request(self.mounted());self.assertEqual(status,'200 OK');self.assertEqual(headers['Cache-Control'],'no-store');self.assertIn('Content-Security-Policy',headers);self.assertEqual(int(headers['Content-Length']),len(body))
    def test_head(self):self.assertEqual(self.request(self.mounted(),method='HEAD')[2],b'')
    def test_post_rejected(self):self.assertEqual(self.request(self.mounted(),method='POST')[0],'405 Method Not Allowed')
    def test_json(self):
        status,headers,body=self.request(self.mounted(),PREFIX+'/evidence.json');self.assertEqual(status,'200 OK');self.assertEqual(json.loads(body)['mode'],'SYNTHETIC_OFFLINE_ONLY');self.assertNotIn('legacy_demo',json.loads(body))
    def test_json_auth(self):self.assertEqual(self.request(self.mounted(),PREFIX+'/evidence.json',authorized=False)[0],'403 Forbidden')
