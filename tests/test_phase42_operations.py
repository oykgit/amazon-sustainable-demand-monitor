import copy, os
from datetime import datetime, timezone, timedelta
import pytest
from phase42_operations import Operations, validate, report, demonstration, messages
from phase42_postgres import demonstration as pg_demo

NOW=datetime(2026,11,30,tzinfo=timezone.utc)
@pytest.fixture(scope='module')
def data():return report()

@pytest.mark.parametrize('field,value',[('live_authorized',True),('purchases_enabled',True),('network_requests',1),('paid_calls',1),('production_ready',True),('database_writes',1),('verified_opportunities',1)])
def test_unsafe_root(data,field,value):
    r=copy.deepcopy(data);r[field]=value
    with pytest.raises(ValueError):validate(r)

@pytest.mark.parametrize('change',[lambda r:r['rows'].append(r['rows'][0]),lambda r:r['rows'][0].update(purchase_quantity=1),lambda r:r['rows'][0]['provenance'].update(authenticated=True),lambda r:r['rows'][0].update(decision='Candidate'),lambda r:r['rows'][0]['methods'][0].update(decision='Candidate'),lambda r:r['counts'].update(Rejected=0),lambda r:r['actual_allocation'].update(reserved_peak_eur='1'),lambda r:r.update(mode='LIVE'),lambda r:r['rows'][0].update(decision='Review')])
def test_unsafe_payload(data,change):
    r=copy.deepcopy(data);change(r)
    with pytest.raises(ValueError):validate(r)

def test_reopen(tmp_path,data):
    p=tmp_path/'a.db';o=Operations(p)
    assert o.persist(data,NOW)['report_previews_added']==3;o.close()
    o=Operations(p)
    try:
        assert o.persist(data,NOW)=={'queue':{'inserted':0,'duplicates':9},'report_previews_added':0}
        assert o.persist(data,NOW+timedelta(days=1))['report_previews_added']==1
        s=o.latest();assert len(s['queue'])==9 and len(s['outbox'])==4
        assert s['recommendations']==data
    finally:o.close()

def test_new_week(tmp_path,data):
    o=Operations(tmp_path/'a.db')
    try:
        o.persist(data,NOW);assert o.persist(data,NOW+timedelta(days=7))['report_previews_added']==2
    finally:o.close()

def test_conflict(tmp_path,data):
    o=Operations(tmp_path/'a.db')
    try:
        o.persist(data,NOW); r=copy.deepcopy(data);r['remaining_gates'].append('TEST')
        with pytest.raises(ValueError,match='CONFLICT'):o.persist(r,NOW)
        assert o.latest()['recommendations']==data
    finally:o.close()

def test_integrity(tmp_path,data):
    o=Operations(tmp_path/'a.db')
    try:
        o.persist(data,NOW);o.q.conn.execute("UPDATE phase42_runs SET fingerprint='bad'")
        with pytest.raises(ValueError,match='INTEGRITY'):o.latest()
    finally:o.close()

def test_empty(tmp_path):
    o=Operations(tmp_path/'a.db')
    try:assert o.latest() is None
    finally:o.close()

def test_no_alert_for_rejected(data):
    assert {m[0] for m in messages(data,NOW)}=={'daily','weekly','system'}

def test_network_guard(monkeypatch):
    import socket
    def blocked(*a,**k):raise AssertionError('network')
    monkeypatch.setattr(socket,'socket',blocked);monkeypatch.setattr(socket,'getaddrinfo',blocked)
    assert demonstration()['emails_sent']==0

@pytest.mark.skipif(os.getenv('PHASE40F_LOCAL_PG')!='1',reason='disposable PostgreSQL required')
def test_pg_parity():
    a=demonstration();b=pg_demo();a.pop('mode');b.pop('mode');assert a==b

def test_atomic_rollback(tmp_path,data):
    o=Operations(tmp_path/'a.db')
    try:
        o.q.conn.execute("CREATE TRIGGER stop_report BEFORE INSERT ON phase42_outbox BEGIN SELECT RAISE(ABORT,'stop'); END")
        import sqlite3
        with pytest.raises(sqlite3.IntegrityError):o.persist(data,NOW)
        assert o.latest() is None and not o.q.snapshot()
    finally:o.close()
