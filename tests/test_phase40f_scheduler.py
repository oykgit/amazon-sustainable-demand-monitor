import sqlite3
from datetime import datetime,timedelta,timezone
from pathlib import Path
import pytest
from phase40f_scheduler import Queue,identity,stamp,demonstration,INTERVALS
from phase40a_orchestration import SAFETY

NOW=datetime(2026,11,29,tzinfo=timezone.utc)
def row(**kwargs):
    return dict(dict(market='IE',engine='RESELLING',asin='B40B000001',source_ref='FIX-A',status='REVIEW_REQUIRED',**SAFETY),**kwargs)

@pytest.fixture
def queue(tmp_path):
    q=Queue(tmp_path/'queue.sqlite'); yield q; q.close()

def seed(q,**kw):
    q.ingest([row(**kw)],NOW); return NOW+timedelta(days=7 if kw.get('status')!='REJECTED' else 30)

def test_persistent_reopen(tmp_path):
    path=tmp_path/'q'; q=Queue(path); q.ingest([row()],NOW); before=q.snapshot(); q.close(); q=Queue(path)
    assert q.snapshot()==before; assert q.ingest([row()],NOW+timedelta(days=1))=={'inserted':0,'duplicates':1}; q.close()

def test_duplicate_does_not_change_due(queue):
    seed(queue); before=queue.snapshot(); queue.ingest([row(status='REJECTED')],NOW+timedelta(days=1)); assert queue.snapshot()==before

@pytest.mark.parametrize('field,value',[('market','US'),('engine','OTHER'),('asin','123'),('source_ref',''),('source_ref','https://bad'),('status','CANDIDATE'),('live_authorized',True),('paid_calls',1),('database_writes',False),('production_ready',True)])
def test_invalid_atomic(queue,field,value):
    with pytest.raises(ValueError): queue.ingest([row(),row(**{field:value})],NOW)
    assert queue.snapshot()==[]

@pytest.mark.parametrize('field,value',[('market','UK'),('asin','B40B000002'),('source_ref','FIX-B')])
def test_identity_scope(field,value): assert identity(row())[0]!=identity(row(**{field:value}))[0]

def test_launch_identity():
    x=row(engine='FBA_LAUNCH',design_id='a'*64); assert identity(x)[3]=='a'*64
    with pytest.raises(ValueError):identity(dict(x,design_id='z'*64))

def test_early_claim(queue):
    due=seed(queue); assert queue.claim(due-timedelta(seconds=1))==[]; assert len(queue.claim(due))==1

def test_rejected_interval(queue):
    due=seed(queue,status='REJECTED'); assert queue.claim(due-timedelta(days=1))==[]; assert len(queue.claim(due))==1

def test_cap_persists(tmp_path):
    p=tmp_path/'q'; q=Queue(p); q.ingest([row(source_ref=f'FIX-{i}') for i in range(3)],NOW); due=NOW+timedelta(days=7)
    first=q.claim(due,daily_cap=1); q.finish(first[0],due,'REJECTED'); q.close(); q=Queue(p)
    assert q.claim(due,daily_cap=1)==[]; assert len(q.claim(due+timedelta(days=1),daily_cap=1))==1; q.close()

def test_zero_cap(queue):
    due=seed(queue); assert queue.claim(due,daily_cap=0)==[]

@pytest.mark.parametrize('kw',[{'limit':0},{'limit':101},{'daily_cap':-1},{'daily_cap':True},{'lease_minutes':0},{'lease_minutes':61}])
def test_limits(queue,kw):
    with pytest.raises(ValueError):queue.claim(NOW,**kw)

def test_lease_excludes_second_connection(tmp_path):
    p=tmp_path/'q'; a=Queue(p); b=Queue(p); due=seed(a); first=a.claim(due)
    assert len(first)==1 and b.claim(due)==[]; b.finish(first[0],due,'REVIEW_REQUIRED'); assert a.snapshot()[0]['state']=='WAITING'; a.close(); b.close()

def test_expired_lease_token(queue):
    due=seed(queue); old=queue.claim(due)[0]; now=due+timedelta(minutes=15); new=queue.claim(now)[0]; assert old['token']!=new['token']
    with pytest.raises(ValueError):queue.finish(old,now,'REJECTED')
    queue.finish(new,now,'REJECTED')

def test_retry_backoff(queue):
    due=seed(queue); task=queue.claim(due)[0]; queue.finish(task,due,'TEMPORARY_FAILURE'); assert queue.claim(due+timedelta(minutes=14))==[]
    later=due+timedelta(minutes=15); task=queue.claim(later)[0]; queue.finish(task,later,'TEMPORARY_FAILURE'); assert queue.claim(later+timedelta(minutes=29))==[]
    later+=timedelta(minutes=30); task=queue.claim(later)[0]; queue.finish(task,later,'TEMPORARY_FAILURE'); assert queue.snapshot()[0]['state']=='PAUSED'; assert queue.claim(later+timedelta(days=90))==[]

def test_expiration_pauses_after_three(queue):
    due=seed(queue)
    for i in range(3): assert len(queue.claim(due+timedelta(minutes=15*i)))==1
    assert queue.claim(due+timedelta(minutes=45))==[]; assert queue.snapshot()[0]['state']=='PAUSED'

def test_permanent_conflict(queue):
    due=seed(queue); t=queue.claim(due)[0]; queue.finish(t,due,'PERMANENT_CONFLICT'); assert queue.claim(due+timedelta(days=365))==[]

def test_repeat_completion_rejected(queue):
    due=seed(queue); t=queue.claim(due)[0]; queue.finish(t,due,'REVIEW_REQUIRED')
    with pytest.raises(ValueError):queue.finish(t,due,'REVIEW_REQUIRED')

def test_wrong_token(queue):
    due=seed(queue); t=queue.claim(due)[0]
    with pytest.raises(ValueError):queue.finish(dict(t,token='wrong'),due,'REJECTED')

def test_invalid_result(queue):
    due=seed(queue); t=queue.claim(due)[0]
    with pytest.raises(ValueError):queue.finish(t,due,'PURCHASE')

def test_order_overdue_first(queue):
    queue.ingest([row(source_ref='A',status='REJECTED')],NOW); queue.ingest([row(source_ref='B')],NOW+timedelta(days=29)); t=queue.claim(NOW+timedelta(days=40),limit=1)[0]; assert t['id']==identity(row(source_ref='A'))[0]

@pytest.mark.parametrize('when',[datetime(2026,1,1),NOW.replace(microsecond=1),NOW.astimezone(timezone(timedelta(hours=1)))])
def test_timestamp(when):
    with pytest.raises(ValueError):stamp(when)

def test_demo_offline(monkeypatch):
    import socket
    def blocked(*a,**k): raise AssertionError('network')
    monkeypatch.setattr(socket,'socket',blocked); monkeypatch.setattr(socket,'getaddrinfo',blocked)
    r=demonstration(); assert r['initial']=={'inserted':9,'duplicates':0}; assert r['repeat']=={'inserted':0,'duplicates':9}; assert r['early_claims']==r['same_day_extra_claims']==0; assert r['first_due_claims']==r['next_day_claims']==5; assert len(r['queue'])==9; assert r['phase40e_completion_required']; assert all(r[k]==v for k,v in SAFETY.items())

def test_clock_regression(queue):
    due=seed(queue); queue.claim(due)
    with pytest.raises(ValueError,match='CLOCK_REGRESSION'):queue.claim(due-timedelta(seconds=1))

def test_review_before_rejected_same_due(queue):
    queue.ingest([row(source_ref='A',status='REJECTED')],NOW)
    queue.ingest([row(source_ref='B')],NOW+timedelta(days=23))
    t=queue.claim(NOW+timedelta(days=30),limit=1)[0]
    assert t['id']==identity(row(source_ref='B'))[0]
