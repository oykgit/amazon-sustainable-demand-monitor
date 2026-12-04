import sqlite3
from contextlib import contextmanager
from datetime import datetime,timezone,timedelta
import pytest
import phase42_permanent as p

NOW=datetime(2026,11,30,tzinfo=timezone.utc)
@pytest.fixture(scope='module')
def data():return p.report()
class Adapter:
    def __init__(self,c):self.c=c
    def execute(self,s,args=()):return self.c.execute(s.replace('%s','?').replace('phase42_operational.',''),args)
@pytest.fixture
def tx(tmp_path):
    path=tmp_path/'permanent.db'
    with sqlite3.connect(path) as c:
        a=Adapter(c)
        for s in p.DDL:a.execute(s)
    @contextmanager
    def transaction(role):
        c=sqlite3.connect(path)
        try:
            c.execute('BEGIN IMMEDIATE');yield Adapter(c);c.commit()
        except BaseException:c.rollback();raise
        finally:c.close()
    return transaction

def test_disabled():assert p.run({})=={'status':'DISABLED'}
def test_migration_disabled():
    with pytest.raises(PermissionError):p.migrate({})
def test_persist_reopen(tx,data):
    with tx('ingestion') as c:assert p.persist(c,data,NOW)['new_snapshot']
    with tx('ingestion') as c:
        assert not p.persist(c,data,NOW)['new_snapshot'];s=p.latest(c);assert len(s['tasks'])==9 and len(s['outbox'])==2
    with tx('ingestion') as c:assert p.persist(c,data,NOW+timedelta(days=30))['synthetic_checks']==5
    with tx('ingestion') as c:assert p.persist(c,data,NOW+timedelta(days=30))['synthetic_checks']==0

def test_week(tx,data):
    with tx('ingestion') as c:p.persist(c,data,NOW);p.persist(c,data,NOW+timedelta(days=1));r=p.persist(c,data,NOW+timedelta(days=7))
    assert r['weekly']['missing_days']==5 and r['weekly']['decision_occurrences']=={'Rejected':18}

def test_conflict(tx,data):
    with tx('ingestion') as c:p.persist(c,data,NOW)
    with pytest.raises(ValueError,match='CONFLICT'):
        with tx('ingestion') as c:p.persist(c,dict(data,remaining_gates=['changed']),NOW)

def test_rollback(tx,data):
    with pytest.raises(RuntimeError):
        with tx('ingestion') as c:p.persist(c,data,NOW);raise RuntimeError()
    with tx('reader') as c:assert p.latest(c) is None

ENV={'PHASE42_EMAIL_ENABLED':'true','REPORT_RECIPIENT_EMAIL':p.RECIPIENT,'BREVO_API_KEY':'fake','BREVO_SENDER_EMAIL':'sender@example.org'}
def test_email_gate(tx):assert p.deliver_one(tx,{})=='DISABLED'
def test_recipient(tx):
    with pytest.raises(ValueError):p.deliver_one(tx,dict(ENV,REPORT_RECIPIENT_EMAIL='wrong@example.org'))
@pytest.mark.parametrize('success',[True,False])
def test_delivery(tx,data,success):
    with tx('ingestion') as c:p.persist(c,data,NOW)
    calls=[]
    def sender(subject,body,env):
        calls.append(subject)
        if not success:raise TimeoutError()
        return {'accepted':True,'message_id':'test-id'}
    expected='ACCEPTED' if success else 'UNCONFIRMED'
    assert p.deliver_one(tx,ENV,sender)==expected
    assert p.deliver_one(tx,ENV,sender)==expected
    assert p.deliver_one(tx,ENV,sender)=='EMPTY' and len(calls)==2

def test_interrupted_claim(tx,data):
    with tx('ingestion') as c:p.persist(c,data,NOW)
    def crash(*a,**k):raise KeyboardInterrupt()
    with pytest.raises(KeyboardInterrupt):p.deliver_one(tx,ENV,crash)
    assert p.deliver_one(tx,ENV,lambda *a,**k:{'accepted':True,'message_id':'ok'})=='ACCEPTED'
    assert p.deliver_one(tx,ENV,crash)=='EMPTY'
    with tx('reader') as c:assert {x[2] for x in p.latest(c)['outbox']}=={'CLAIMED','ACCEPTED'}

@pytest.mark.skipif(__import__('os').getenv('PHASE40F_LOCAL_PG')!='1',reason='local postgres required')
def test_pg(data):
    from phase40f_postgres import connect_local
    with connect_local() as c:
        c.execute('CREATE SCHEMA phase42_operational')
        try:
            for s in p.DDL:c.execute(s)
            with c.transaction():p.persist(c,data,NOW)
            with connect_local() as other:
                with other.transaction():assert not p.persist(other,data,NOW)['new_snapshot'];assert len(p.latest(other)['tasks'])==9
        finally:c.execute('DROP SCHEMA phase42_operational CASCADE')


def test_mapping_rows_end_to_end(tmp_path,data):
    from phase40f_postgres import Row
    path=tmp_path/'mapping.db'
    def factory(cursor, values):
        return Row(zip([col[0] for col in cursor.description],values))
    @contextmanager
    def transaction(role):
        c=sqlite3.connect(path);c.row_factory=factory
        try:
            c.execute('BEGIN IMMEDIATE');yield Adapter(c);c.commit()
        except BaseException:c.rollback();raise
        finally:c.close()
    with transaction('ingestion') as c:
        for statement in p.DDL:c.execute(statement)
        assert p.persist(c,data,NOW)['new_snapshot']
    with transaction('ingestion') as c:
        assert not p.persist(c,data,NOW)['new_snapshot']
        assert p.latest(c)['recommendations']==data
        assert len(p.latest(c)['tasks'])==9
        assert p.persist(c,data,NOW+timedelta(days=30))['synthetic_checks']==5
        assert p.aggregate(c,'2026-11-30','2026-12-01')['decision_occurrences']=={'Rejected':9}
    assert p.deliver_one(transaction,ENV,lambda *a,**k:{'accepted':True,'message_id':'mapping-test'})=='ACCEPTED'
    with transaction('reader') as c:
        assert any(row[2]=='ACCEPTED' for row in p.latest(c)['outbox'])
        assert sum(row[3] for row in p.latest(c)['tasks'])==5


def test_recovery_daily_budget(tx,data):
    day=NOW.date().isoformat()
    with tx('ingestion') as c:
        assert p.persist(c,data,NOW)['synthetic_checks']==0
        ids=[r[0] for r in c.execute('SELECT id FROM tasks ORDER BY id').fetchall()]
        for k in ids[:2]:c.execute('UPDATE tasks SET due=? WHERE id=?',(day,k))
    with tx('ingestion') as c:
        r=p.persist(c,data,NOW);assert not r['new_snapshot'] and r['synthetic_checks']==2
        for k in ids[2:]:c.execute('UPDATE tasks SET due=? WHERE id=?',(day,k))
    with tx('ingestion') as c:
        assert p.persist(c,data,NOW)['synthetic_checks']==3
    with tx('ingestion') as c:
        assert p.persist(c,data,NOW)['synthetic_checks']==0
        assert c.execute('SELECT used FROM daily_check_budget WHERE day=?',(day,)).fetchone()[0]==5
        assert sum(r[3] for r in p.latest(c)['tasks'])==5
        assert len(p.latest(c)['outbox'])==2
    with tx('ingestion') as c:
        assert p.persist(c,data,NOW+timedelta(days=1))['synthetic_checks']==4
        assert sum(r[3] for r in p.latest(c)['tasks'])==9


def test_legacy_snapshot_fail_closed(tx,data):
    day=NOW.date().isoformat()
    with tx('ingestion') as c:
        p.persist(c,data,NOW)
        c.execute('DELETE FROM daily_check_budget')
        c.execute('UPDATE tasks SET due=?',(day,))
    with tx('ingestion') as c:
        assert p.persist(c,data,NOW)['synthetic_checks']==0
        assert c.execute('SELECT used FROM daily_check_budget').fetchone()[0]==5
    with tx('ingestion') as c:
        assert p.persist(c,data,NOW+timedelta(days=1))['synthetic_checks']==5


def test_recovery_budget_rollback(tx,data):
    with tx('ingestion') as c:
        p.persist(c,data,NOW)
        c.execute('UPDATE tasks SET due=?',(NOW.date().isoformat(),))
    with pytest.raises(RuntimeError):
        with tx('ingestion') as c:
            assert p.persist(c,data,NOW)['synthetic_checks']==5
            raise RuntimeError('rollback')
    with tx('ingestion') as c:
        assert c.execute('SELECT used FROM daily_check_budget').fetchone()[0]==0
        assert sum(r[3] for r in p.latest(c)['tasks'])==0
        assert p.persist(c,data,NOW)['synthetic_checks']==5
