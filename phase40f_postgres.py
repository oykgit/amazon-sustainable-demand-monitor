"""Disposable PostgreSQL scheduler adapter; deliberately no Neon credentials or production transport."""
import os
import re
import json
from contextlib import contextmanager
from datetime import datetime, timedelta
from uuid import uuid4
from phase40f_scheduler import Queue, DDL, UTC, SAFETY, enrichment_report

# Reuse the tested queue state machine. Only these SQLite dialect constructs need translation.
PG_DDL = DDL.replace('id INTEGER PRIMARY KEY, task', 'id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY, task')

def translate(query):
    if query.startswith('INSERT OR IGNORE INTO queue'):
        query = query.replace('INSERT OR IGNORE', 'INSERT', 1) + ' ON CONFLICT(id) DO NOTHING'
    if 'units=units+excluded.units' in query:
        query = query.replace('units=units+excluded.units', 'units=usage.units+excluded.units')
    return query.replace('?', '%s')

class Row(dict):
    def __getitem__(self, key):
        if isinstance(key, int): return tuple(self.values())[key]
        return super().__getitem__(key)

def row_factory(cursor):
    names = [c.name for c in cursor.description] if cursor.description else []
    return lambda values: Row(zip(names, values))

class Adapter:
    def __init__(self, conn): self.raw = conn
    def execute(self, query, params=()): return self.raw.execute(translate(query), params)
    def close(self): self.raw.close()


def connect_local():
    if os.getenv('PHASE40F_LOCAL_PG') != '1': raise RuntimeError('DISPOSABLE_POSTGRES_ONLY')
    import psycopg
    # No DSN/environment credential fallback. Explicit local service parameters.
    return psycopg.connect(host='127.0.0.1', hostaddr='127.0.0.1', port=5432,
        dbname='phase40f_test', user='phase40f_test', password='local_test_only',
        sslmode='disable', connect_timeout=5, autocommit=True, row_factory=row_factory,
        options='-c search_path=pg_catalog -c statement_timeout=30000 -c lock_timeout=10000')


def schema_name(name):
    if not isinstance(name,str) or not re.fullmatch(r'phase40f_[a-f0-9]{32}',name):
        raise ValueError('INVALID_TEST_SCHEMA')
    return name

@contextmanager
def disposable_schema():
    name = schema_name('phase40f_'+uuid4().hex)
    with connect_local() as conn:
        with conn.transaction():
            conn.execute(f'CREATE SCHEMA {name}')
            conn.execute(f'SET LOCAL search_path = {name}, pg_catalog')
            for statement in PG_DDL.split(';'):
                if statement.strip(): conn.execute(statement)
        try: yield name
        finally: conn.execute(f'DROP SCHEMA {name} CASCADE')

class PostgresQueue(Queue):
    """Same queue contract; schema-wide lock serializes clock, quota, and leases."""
    def __init__(self, name):
        name = schema_name(name)
        raw = connect_local()
        try:
            raw.execute(f'SET search_path = {name}, pg_catalog')
            if raw.execute('SELECT current_schema()').fetchone()[0] != name:
                raise RuntimeError('TEST_SCHEMA_MISSING')
            self.conn = Adapter(raw)
        except BaseException:
            raw.close(); raise

    @contextmanager
    def transaction(self):
        with self.conn.raw.transaction():
            # Lock one table before any state reads/writes. Locks release on rollback/commit.
            self.conn.raw.execute('LOCK TABLE clock IN EXCLUSIVE MODE')
            yield


def demonstration():
    now=datetime(2026,11,29,tzinfo=UTC)
    rows=enrichment_report()['assessments']
    with disposable_schema() as name:
        q=PostgresQueue(name)
        try:
            first=q.ingest(rows,now); early=q.claim(now)
        finally: q.close()
        q=PostgresQueue(name)
        try:
            repeat=q.ingest(rows,now+timedelta(days=1)); due=now+timedelta(days=30)
            batch=q.claim(due,daily_cap=5)
            for i,t in enumerate(batch):q.finish(t,due,'TEMPORARY_FAILURE' if i==0 else 'REJECTED')
            capped=q.claim(due,daily_cap=5)
        finally:q.close()
        q=PostgresQueue(name)
        try:
            nextday=q.claim(due+timedelta(days=1),daily_cap=5)
            for t in nextday:q.finish(t,due+timedelta(days=1),'REJECTED')
            snapshot=q.snapshot(); events=q.conn.execute('SELECT count(*) FROM events').fetchone()[0]
            usage=[dict(r) for r in q.conn.execute('SELECT * FROM usage ORDER BY day')]
        finally:q.close()
    return dict(phase='4.0F',mode='DISPOSABLE_POSTGRES_ONLY',initial=first,repeat=repeat,early_claims=len(early),first_due_claims=len(batch),same_day_extra_claims=len(capped),next_day_claims=len(nextday),queue=snapshot,events=events,simulated_usage=usage,phase40e_completion_required=True,neon_writes=0,provider_refresh_executed=False,**SAFETY)

if __name__=='__main__':print(json.dumps(demonstration(),indent=2))
