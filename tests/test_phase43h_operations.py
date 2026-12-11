from datetime import datetime, timezone
from contextlib import contextmanager
import sqlite3
import pytest
import phase42_permanent as p
import phase42_render_delivery as worker
import phase43h_operations as h

DAY='2026-12-10'
ENV={'PHASE42_RENDER_DELIVERY_ENABLED':'true'}
OK={'http_status':200,'status':'COMPLETE','email':['ACCEPTED','EMPTY']}

def transient(status=500, category='HTTP_ERROR', key='account'):
    diag={'email_sent':False,'account':{'category':'NOT_RUN'},'senders':{'category':'NOT_RUN'}}
    if key=='senders':diag['account']={'category':'PASS','http_status':200}
    diag[key]={'category':category,'http_status':status}
    return {'http_status':503,'status':'PREFLIGHT_FAILED','diagnostic':diag}

@pytest.mark.parametrize('status,category',[(500,'HTTP_ERROR'),(502,'HTTP_ERROR'),(503,'HTTP_ERROR'),(504,'HTTP_ERROR'),(429,'RATE_LIMIT')])
@pytest.mark.parametrize('key',['account','senders'])
def test_retry(status,category,key):
    seq=iter([transient(status,category,key),OK]); waits=[]
    result=h.recover_delivery(ENV,invoke=lambda *a:next(seq),sleep=waits.append)
    assert result==dict(status='COMPLETE',attempts=2,success=True,accepted=1,queue_exhausted=True) and waits==[30]

@pytest.mark.parametrize('result',[None,{}, {'http_status':None,'status':'TRIGGER_UNCONFIRMED_CHECK_LEDGER'}, {'http_status':502,'status':'DELIVERY_UNCONFIRMED'}, {'http_status':503,'status':'OPERATION_UNCONFIRMED_RECONCILE_LEDGER'}, {'http_status':409,'status':'BUSY'}, {'http_status':503,'status':'EMAIL_CONFIGURATION_INVALID'}, transient(401,'AUTHENTICATION_REJECTED'),transient(403,'IP_RESTRICTION_REPORTED'),transient(400,'BAD_REQUEST'),transient(404),transient(None,'NETWORK_OR_TLS_FAILURE'),transient(None,'INVALID_OR_UNCONFIRMED_RESPONSE'), {'http_status':200,'status':'COMPLETE','email':['UNCONFIRMED']}, {'http_status':200,'status':'COMPLETE','email':['EMPTY','ACCEPTED']}, {'http_status':200,'status':'COMPLETE','email':[]}])
def test_no_retry(result):
    calls=[]; waits=[]
    def invoke(*a): calls.append(a);return result
    r=h.recover_delivery(ENV,invoke=invoke,sleep=waits.append)
    assert not r['success'] and r['attempts']==1 and len(calls)==1 and waits==[]

@pytest.mark.parametrize('change',[{'email_sent':True},{'email_sent':None},{'account':{'category':'AUTHENTICATION_REJECTED','http_status':401}},{'senders':None}])
def test_malformed_preflight(change):
    r=transient();r['diagnostic'].update(change)
    assert not h.temporary_preflight(r)

def test_exhaustion():
    waits=[];r=h.recover_delivery(ENV,invoke=lambda *a:transient(),sleep=waits.append)
    assert r['status']=='PREFLIGHT_RETRY_EXHAUSTED' and r['attempts']==3 and waits==[30,60]

def test_disabled():
    assert h.recover_delivery({},invoke=lambda *a:pytest.fail('network'))['attempts']==0

def test_exception():
    def invoke(*a):raise TimeoutError()
    assert h.recover_delivery(ENV,invoke=invoke,sleep=lambda *a:pytest.fail('retry'))['status']=='TRIGGER_UNCONFIRMED_CHECK_LEDGER'

def test_three_accepted_not_exhausted():
    r=h.recover_delivery(ENV,invoke=lambda *a:dict(OK,email=['ACCEPTED']*3))
    assert r['success'] and r['accepted']==3 and not r['queue_exhausted']

class Adapter:
    def __init__(self,c):self.c=c
    def execute(self,s,args=()):return self.c.execute(s.replace('%s','?').replace('phase42_operational.',''),args)

@pytest.fixture(scope='module')
def data():return p.report()

@pytest.fixture
def tx(tmp_path):
    path=tmp_path/'test.db'
    with sqlite3.connect(path) as c:
        a=Adapter(c)
        for s in p.DDL:a.execute(s)
    @contextmanager
    def trans(role):
        c=sqlite3.connect(path)
        try:
            if role=='reader':c.execute('PRAGMA query_only=ON')
            c.execute('BEGIN IMMEDIATE' if role!='reader' else 'BEGIN');yield Adapter(c);c.commit()
        except BaseException:c.rollback();raise
        finally:c.close()
    return trans

def stamp(day):return datetime.fromisoformat(day).replace(tzinfo=timezone.utc)

def test_no_history(tx):
    with tx('reader') as c:r=h.operational_health(c,DAY)
    assert not r['history_known'] and r['missing_completed_days']==[] and r['daily_checks_remaining'] is None

def test_missing_day_and_no_backfill(tx,data):
    with tx('ingestion') as c:
        p.persist(c,data,stamp('2026-12-07'));p.persist(c,data,stamp('2026-12-08'));p.persist(c,data,stamp(DAY),enhanced=True)
    with tx('reader') as c:
        r=h.operational_health(c,DAY);days=c.execute('SELECT day FROM snapshots ORDER BY day').fetchall()
    assert r['missing_completed_days']==['2026-12-09'] and r['today_observed'] and not r['history_backfilled']
    assert days==[('2026-12-07',),('2026-12-08',),(DAY,)]

def test_today_pending_not_missing(tx,data):
    with tx('ingestion') as c:p.persist(c,data,stamp('2026-12-08'))
    with tx('reader') as c:r=h.operational_health(c,DAY)
    assert r['missing_completed_days']==['2026-12-09'] and not r['today_observed']

def test_future_observation_rejected(tx,data):
    with tx('ingestion') as c:p.persist(c,data,stamp('2026-12-11'))
    with tx('reader') as c,pytest.raises(ValueError,match='CLOCK_REGRESSION'):h.operational_health(c,DAY)

def test_read_only_and_corrupt_snapshot(tx,data):
    with tx('ingestion') as c:
        p.persist(c,data,stamp(DAY));c.execute("UPDATE snapshots SET fingerprint='bad'")
    with tx('reader') as c,pytest.raises(ValueError,match='SNAPSHOT_INTEGRITY'):h.operational_health(c,DAY)

def test_old_body_immutable_and_new_readable(tx,data):
    with tx('ingestion') as c:
        p.persist(c,data,stamp('2026-12-08'))
        old=c.execute('SELECT id,body,state FROM outbox ORDER BY id').fetchall()
        p.persist(c,data,stamp('2026-12-08'),enhanced=True)
        assert c.execute('SELECT id,body,state FROM outbox ORDER BY id').fetchall()==old
        p.persist(c,data,stamp(DAY),enhanced=True)
        body=c.execute("SELECT body FROM outbox WHERE kind='daily' AND period=%s",(DAY,)).fetchone()[0]
        assert body.startswith(h.PREFIX) and 'Rejected: 9' in body and '2026-12-09' in body and 'Commercial alerts: withheld' in body
        assert all(c.execute('SELECT body,state FROM outbox WHERE id=%s',(i,)).fetchone()==(b,s) for i,b,s in old)
        before=c.execute('SELECT id,body,state FROM outbox ORDER BY id').fetchall()
        p.persist(c,data,stamp(DAY),enhanced=True)
        assert c.execute('SELECT id,body,state FROM outbox ORDER BY id').fetchall()==before

def test_weekly_missing_and_occurrences(tx,data):
    with tx('ingestion') as c:
        p.persist(c,data,stamp('2026-12-01'));p.persist(c,data,stamp('2026-12-06'));p.persist(c,data,stamp('2026-12-07'),enhanced=True)
        body=c.execute("SELECT body FROM outbox WHERE kind='weekly'").fetchone()[0]
    assert 'Observed dates: 2 of 7' in body and 'Rejected: 18' in body and 'not distinct products' in body and '2026-11-30' in body

@pytest.mark.parametrize('state',['CLAIMED','UNCONFIRMED'])
def test_uncertain_ledger_preserved(tx,data,state):
    with tx('ingestion') as c:
        p.persist(c,data,stamp('2026-12-08'));c.execute('UPDATE outbox SET state=%s',(state,))
        p.persist(c,data,stamp(DAY),enhanced=True)
    with tx('reader') as c:r=h.operational_health(c,DAY)
    assert r['reconciliation_required']==2 and r['ledger_counts'][state]==2

@pytest.mark.parametrize('window',[0,91,True,'14'])
def test_window_invalid(tx,window):
    with tx('reader') as c,pytest.raises(ValueError):h.operational_health(c,DAY,window)

def test_worker_recovery_integration(tx,data):
    token='a'*43
    env=dict(ENV,PHASE42_RENDER_TOKEN=token,PHASE42_EMAIL_ENABLED='true',BREVO_API_KEY='fake',BREVO_SENDER_EMAIL=p.RECIPIENT,REPORT_RECIPIENT_EMAIL=p.RECIPIENT)
    with tx('ingestion') as c:
        p.persist(c,data,stamp(DAY),enhanced=True)
        c.execute("UPDATE outbox SET state='UNCONFIRMED' WHERE kind='system'")
    probes=iter([transient()['diagnostic'],{'account':{'category':'PASS'},'senders':{'category':'PASS'},'sender_status':'ACTIVE','email_sent':False}]); sent=[];waits=[]
    def sender(subject,body,env):sent.append(body);return {'accepted':True,'message_id':'fake-id'}
    def invoke(e,mode):
        status,body=worker.dispatch('/'+mode,'Bearer '+token,e,tx=tx,sender=sender,probe=lambda e:next(probes))
        return dict(body,http_status=status)
    result=h.recover_delivery(env,invoke=invoke,sleep=waits.append)
    assert result['success'] and result['attempts']==2 and len(sent)==1 and waits==[30]
    with tx('reader') as c:r=h.operational_health(c,DAY)
    assert r['ledger_counts']['ACCEPTED']==1 and r['ledger_counts']['UNCONFIRMED']==1

def test_preview():
    r=h.report();assert [x['phase'] for x in r['fixture_summaries']]==list(h.PHASES)
    assert not r['commercial_alerts_enabled'] and not r['history_backfill_enabled'] and r['verified_opportunities']==0

@pytest.mark.skipif(__import__('os').getenv('PHASE40F_LOCAL_PG')!='1',reason='local postgres required')
def test_pg_enhanced(data):
    from phase40f_postgres import connect_local
    with connect_local() as c:
        c.execute('CREATE SCHEMA phase42_operational')
        try:
            for s in p.DDL:c.execute(s)
            with c.transaction():
                p.persist(c,data,stamp('2026-12-08'))
                p.persist(c,data,stamp(DAY),enhanced=True)
            with connect_local() as other:
                with other.transaction():
                    other.execute('SET TRANSACTION READ ONLY')
                    r=h.operational_health(other,DAY)
                    assert r['missing_completed_days']==['2026-12-09'] and r['today_observed']
                    row=other.execute("SELECT body FROM phase42_operational.outbox WHERE kind='daily' AND period=%s",(DAY,)).fetchone()
                    assert 'Rejected: 9' in p.row_values(row)[0]
        finally:c.execute('DROP SCHEMA phase42_operational CASCADE')
