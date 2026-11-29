import os
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from datetime import datetime,timedelta,timezone
import pytest
from phase40f_postgres import translate,schema_name,connect_local,disposable_schema,PostgresQueue,demonstration
from phase40a_orchestration import SAFETY
NOW=datetime(2026,11,29,tzinfo=timezone.utc)
DUE=NOW+timedelta(days=7)
PG=pytest.mark.skipif(os.getenv('PHASE40F_LOCAL_PG')!='1',reason='Disposable CI PostgreSQL required')
def row(i=0,**kw):
    return dict(dict(market='IE',engine='RESELLING',asin='B40B000001',source_ref=f'FIX-{i}',status='REVIEW_REQUIRED',**SAFETY),**kw)

@pytest.mark.parametrize('bad',['public','phase40f_x','phase40f_'+'a'*32+';DROP','',None])
def test_invalid_schema(bad):
    with pytest.raises(ValueError):schema_name(bad)

def test_valid_schema():assert schema_name('phase40f_'+'a'*32)=='phase40f_'+'a'*32

def test_guard(monkeypatch):
    monkeypatch.delenv('PHASE40F_LOCAL_PG',raising=False)
    monkeypatch.setenv('DATABASE_URL','postgresql://example.invalid/db')
    with pytest.raises(RuntimeError,match='DISPOSABLE'):connect_local()

def test_sql_translation():
    assert translate('INSERT OR IGNORE INTO queue(id) VALUES (?)')=='INSERT INTO queue(id) VALUES (%s) ON CONFLICT(id) DO NOTHING'
    assert translate('INSERT INTO usage VALUES (?,?) ON CONFLICT(day) DO UPDATE SET units=units+excluded.units').endswith('units=usage.units+excluded.units')

@pytest.fixture
def pg():
    with disposable_schema() as name:
        q=PostgresQueue(name)
        try:yield name,q
        finally:q.close()

@PG
def test_persistence(pg):
    name,q=pg; q.ingest([row()],NOW); before=q.snapshot(); other=PostgresQueue(name)
    try:assert other.snapshot()==before; assert other.ingest([row()],NOW)=={'inserted':0,'duplicates':1}
    finally:other.close()

@PG
def test_rollback(pg):
    _,q=pg
    with pytest.raises(ValueError):q.ingest([row(),row(1,market='US')],NOW)
    assert q.snapshot()==[]; assert q.conn.execute('SELECT count(*) FROM events').fetchone()[0]==0
    assert q.conn.execute('SELECT count(*) FROM clock').fetchone()[0]==0

@PG
def test_concurrent_claim_and_cap(pg):
    name,q=pg; q.ingest([row(i) for i in range(10)],NOW); barrier=Barrier(2)
    def worker():
        other=PostgresQueue(name)
        try:barrier.wait(timeout=10); return other.claim(DUE,limit=4,daily_cap=5)
        finally:other.close()
    with ThreadPoolExecutor(2) as pool:
        a,b=[f.result(timeout=30) for f in [pool.submit(worker),pool.submit(worker)]]
    assert len(a)+len(b)==5; assert len({t['id'] for t in a+b})==5
    assert q.claim(DUE,daily_cap=5)==[]
    assert q.conn.execute('SELECT units FROM usage').fetchone()[0]==5

@PG
def test_concurrent_duplicate_ingest(pg):
    name,q=pg; barrier=Barrier(2)
    def worker():
        other=PostgresQueue(name)
        try:barrier.wait(timeout=10); return other.ingest([row()],NOW)
        finally:other.close()
    with ThreadPoolExecutor(2) as pool:
        a,b=[f.result(timeout=30) for f in [pool.submit(worker),pool.submit(worker)]]
    assert a['inserted']+b['inserted']==1; assert len(q.snapshot())==1
    assert q.conn.execute('SELECT count(*) FROM events').fetchone()[0]==1

@PG
def test_expired_lease(pg):
    _,q=pg; q.ingest([row()],NOW); old=q.claim(DUE)[0]; later=DUE+timedelta(minutes=15); new=q.claim(later)[0]
    with pytest.raises(ValueError):q.finish(old,later,'REJECTED')
    q.finish(new,later,'REVIEW_REQUIRED'); assert q.snapshot()[0]['attempts']==0

@PG
def test_retry_and_pause(pg):
    _,q=pg; q.ingest([row()],NOW)
    for minutes in (0,15,45):
        at=DUE+timedelta(minutes=minutes); q.finish(q.claim(at)[0],at,'TEMPORARY_FAILURE')
    assert q.snapshot()[0]['state']=='PAUSED'; assert q.claim(DUE+timedelta(days=90))==[]

@PG
def test_clock_rollback(pg):
    _,q=pg; q.ingest([row()],NOW); q.claim(DUE)
    with pytest.raises(ValueError,match='CLOCK_REGRESSION'):q.claim(NOW)
    assert q.snapshot()[0]['state']=='LEASED'

@PG
def test_schema_isolation(pg):
    _,q=pg; assert q.conn.execute("SELECT to_regclass('public.queue') IS NULL").fetchone()[0]
    with disposable_schema() as other_name:
        other=PostgresQueue(other_name)
        try:q.ingest([row()],NOW); assert other.snapshot()==[]
        finally:other.close()

@PG
def test_demo():
    r=demonstration(); assert r['initial']=={'inserted':9,'duplicates':0}; assert r['repeat']=={'inserted':0,'duplicates':9}
    assert r['early_claims']==r['same_day_extra_claims']==0; assert r['first_due_claims']==r['next_day_claims']==5
    assert len(r['queue'])==9 and r['events']==29 and r['neon_writes']==0
    assert all(r[k]==v for k,v in SAFETY.items())
