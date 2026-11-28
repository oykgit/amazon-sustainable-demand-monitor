import sqlite3
import pytest
from phase3d_matching import demo
from phase3e_storage import FixtureStore, demonstration

@pytest.fixture
def store():
    with sqlite3.connect(':memory:') as conn:
        yield FixtureStore(conn)

ARGS=dict(fixture_id='fixture-1',observed_at='2026-01-01T00:00:00Z')

def test_demo():
    r=demonstration(); assert (r['inserted'],r['duplicate_inserted'],r['history_count'])==(1,0,1); assert r['production_database_writes']==0

def test_history(store):
    assert store.save(demo(),**ARGS); assert not store.save(demo(),**ARGS)
    assert store.save(demo(),fixture_id='fixture-1',observed_at='2026-01-02T00:00:00Z')
    assert len(store.history('fixture-1'))==2; assert store.history('fixture-2')==[]

def test_rollback(store):
    store.conn.commit(); store.save(demo(),**ARGS); store.conn.rollback(); assert store.history('fixture-1')==[]

@pytest.mark.parametrize('key,value',[('provenance','LIVE'),('purchase_recommendation',True),('database_writes',False),('browse_requests',1),('source_currency','EUR'),('conflicts',['private@example.com']),('match_status','REJECT_CONFLICT'),('asking_price_plus_shipping','NaN'),('identity_verified',True),('title_exact_match',1)])
def test_bad_evidence(store,key,value):
    r=demo(); r[key]=value
    with pytest.raises(ValueError): store.save(r,**ARGS)
    assert store.history('fixture-1')==[]

def test_extra_field(store):
    with pytest.raises(ValueError): store.save(dict(demo(),seller='private@example.com'),**ARGS)

def test_no_fba_yet(store):
    with pytest.raises(ValueError): store.save(demo(),engine='FBA_LAUNCH',**ARGS)

def test_disk_rejected(tmp_path):
    with sqlite3.connect(tmp_path/'bad.db') as conn:
        with pytest.raises(ValueError): FixtureStore(conn)

def test_invalid_fixture(store):
    with pytest.raises(ValueError): store.save(demo(),fixture_id='private@example.com',observed_at=ARGS['observed_at'])

def test_invalid_timestamp(store):
    with pytest.raises(ValueError): store.save(demo(),fixture_id='fixture-1',observed_at='2026-02-30T00:00:00Z')
