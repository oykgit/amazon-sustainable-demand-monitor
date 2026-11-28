import os
import pytest
from phase3d_matching import demo
from phase3e_storage import FixtureStore

@pytest.mark.skipif(os.getenv('PHASE3E_LOCAL_PG')!='1',reason='Disposable CI PostgreSQL only')
def test_postgres_history_duplicate_rollback():
    import psycopg
    with psycopg.connect(host='127.0.0.1',port=5432,dbname='phase3e_test',user='phase3e_test',password='local_test_only',connect_timeout=5) as conn:
        store=FixtureStore(conn); conn.commit()
        args=dict(fixture_id='fixture-1',observed_at='2026-01-01T00:00:00Z')
        assert store.save(demo(),**args); assert not store.save(demo(),**args)
        conn.commit(); assert len(store.history('fixture-1'))==1
        assert store.save(demo(),fixture_id='fixture-1',observed_at='2026-01-02T00:00:00Z')
        conn.rollback(); assert len(store.history('fixture-1'))==1
        assert conn.execute("SELECT to_regclass('public.phase3e_observations') IS NULL").fetchone()[0]
