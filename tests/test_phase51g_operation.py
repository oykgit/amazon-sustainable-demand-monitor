import datetime as dt
import os,sqlite3,tempfile,unittest
from pathlib import Path
from unittest.mock import Mock
from phase51g_operation import *
from phase51f_reporting import fixture
from phase50g_notifications import Ledger
C=Campaign(NOW,NOW+dt.timedelta(days=30),['101','102'],True)
class Unit(unittest.TestCase):
    def test_live_disabled(self):
        c=Mock(); self.assertEqual(run(c,Mock(),C,NOW,simulated=False)['status'],'LIVE_DISABLED'); self.assertFalse(c.mock_calls)
    def test_expired(self):
        c=Mock(); self.assertEqual(run(c,Mock(),C,C.end)['status'],'EXPIRED'); self.assertFalse(c.mock_calls)
    def test_not_started(self):
        c=Mock(); self.assertEqual(run(c,Mock(),C,NOW-dt.timedelta(seconds=1))['status'],'NOT_STARTED'); self.assertFalse(c.mock_calls)
    def test_unauthorized(self):
        c=Mock(); self.assertEqual(run(c,Mock(),Campaign(NOW,C.end,['101']),NOW)['status'],'AUTHORIZATION_MISSING'); self.assertFalse(c.mock_calls)
    def test_outbox_replay(self):
        r=build(fixture(NOW),NOW)
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)/'db'; c=sqlite3.connect(p); self.assertEqual(enqueue(r,c)['INSERTED'],9); c.close()
            c=sqlite3.connect(p); self.assertEqual(enqueue(r,c)['DUPLICATE'],9); c.close()
    def test_outbox_changed_content(self):
        r=build(fixture(NOW),NOW)
        with sqlite3.connect(':memory:') as c:
            enqueue(r,c); r['notifications'][0]['payload']['changed']=True
            self.assertEqual(enqueue(r,c)['IDENTITY_CONTENT_CONFLICT'],1)
    def test_interrupted_notification(self):
        r=build(fixture(NOW),NOW)
        with sqlite3.connect(':memory:') as c:
            enqueue(r,c); l=Ledger(c); key=r['notifications'][0]['notification_id']; self.assertIsNotNone(l.claim(key)); enqueue(r,c); self.assertIsNone(l.claim(key)); self.assertEqual(l.states()[key],'CLAIMED')
@unittest.skipUnless(os.getenv('PHASE51G_TEST_PG')=='1','disposable PostgreSQL required')
class Pg(unittest.TestCase):
    def setUp(self):
        self.c=connect(); setup(self.c,reset=True); self.o=sqlite3.connect(':memory:')
    def tearDown(self): self.o.close(); self.c.close()
    def test_full_replay(self):
        a=run(self.c,self.o,C,NOW); self.assertEqual(a['status'],'OFFLINE_OPERATION_READY'); self.assertEqual(a['unique_candidates'],3); self.assertEqual(a['finance_records'],2); self.assertEqual(a['inserted'],7); self.assertEqual(a['outbox']['INSERTED'],10); self.assertEqual(a['missing_asins'],['TEST000002','TEST000003']); self.assertFalse(a['production_ready'])
        b=run(self.c,self.o,C,NOW); self.assertEqual(b['inserted'],0); self.assertEqual(b['already_stored'],7); self.assertEqual(b['outbox']['DUPLICATE'],10)
        with self.c,self.c.cursor() as c:
            c.execute('SELECT count(*),sum(reserved) FROM public.keepa_commissioning_requests'); self.assertEqual(c.fetchone(),(2,24))
    def test_uncertain_blocks(self):
        a=run(self.c,self.o,C,NOW,history_raw=b'bad'); self.assertEqual(a['status'],'RESEARCH_BLOCKED'); self.assertEqual(a['history']['status'],'UNCERTAIN'); b=run(self.c,self.o,C,NOW+dt.timedelta(days=1)); self.assertEqual(b['discovery']['status'],'REVIEW_REQUIRED')
    def test_cross_day(self):
        run(self.c,self.o,C,NOW); b=run(self.c,self.o,C,NOW+dt.timedelta(days=1)); self.assertEqual(b['inserted'],0); self.assertEqual(b['finance_records'],2); self.assertEqual(b['history']['status'],'NO_NEW_CANDIDATES'); self.assertEqual(b['status'],'OFFLINE_OPERATION_READY'); self.assertEqual(b['outbox']['DUPLICATE'],1)
    def test_recover_after_research(self):
        from phase51b_campaign import simulate_job
        l=HistoryLedger(self.c); simulate_job(l,C,NOW,C.plan(NOW)['jobs'][0]['job_id'],Path('fixtures/phase51b/finder.json').read_bytes())
        simulate_history(l,C,NOW,json.dumps({'tokensConsumed':1,'products':[example(NOW)]}).encode()); a=run(self.c,self.o,C,NOW); self.assertEqual(a['inserted'],7); self.assertEqual(a['outbox']['INSERTED'],10)

    def test_cli_rehearsal(self):
        from unittest.mock import patch
        import sys
        with tempfile.TemporaryDirectory() as tmp:
            with patch.object(sys, 'argv', ['phase51g_operation.py', '--output-dir', tmp]):
                main()
            report=json.loads((Path(tmp)/'phase51g-report.json').read_text())
            self.assertEqual(report['first']['status'],'OFFLINE_OPERATION_READY')
            self.assertEqual(report['first']['inserted'],7)
            self.assertEqual(report['replay']['inserted'],0)
            self.assertEqual(report['replay']['outbox']['DUPLICATE'],10)
            self.assertTrue((Path(tmp)/'phase51g-preview.html').is_file())
