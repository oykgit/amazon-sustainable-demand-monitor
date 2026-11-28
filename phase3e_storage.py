"""Synthetic-only storage contract. No production connector, migration or provider calls."""
import hashlib
import json
import re
from decimal import Decimal
import sqlite3
from phase3d_matching import demo

FALSE_FIELDS = ('fx_verified','identity_verified','landed_cost_verified','demand_verified',
                'purchase_recommendation','browse_collection_authorized','post_activation_authorized')
ZERO_FIELDS = ('browse_requests','database_writes')
CONFLICTS = {'GTIN_CONFLICT','BRAND_CONFLICT','MODEL_CONFLICT','VARIANT_CONFLICT','PACK_CONFLICT','CONDITION_CONFLICT','NON_NEW_POLICY'}
MISSING = {'GTIN_UNKNOWN','BRAND_UNKNOWN','MODEL_UNKNOWN','VARIANT_UNKNOWN','PACK_UNKNOWN','CONDITION_UNKNOWN'}
DDL = '''CREATE TEMP TABLE phase3e_observations (
 observation_id TEXT PRIMARY KEY, engine TEXT NOT NULL CHECK (engine IN ('RESELLING','FBA_LAUNCH')),
 fixture_id TEXT NOT NULL, observed_at TEXT NOT NULL, evidence TEXT NOT NULL)'''


def canonical_evidence(report):
    expected = demo()
    if not isinstance(report, dict) or set(report) != set(expected):
        raise ValueError('INVALID_FIELDS')
    for key in ('phase','mode','provenance'):
        if report[key] != expected[key]: raise ValueError('NOT_SYNTHETIC')
    if any(report[k] is not False for k in FALSE_FIELDS) or any(type(report[k]) is not int or report[k] != 0 for k in ZERO_FIELDS):
        raise ValueError('UNSAFE_FLAGS')
    if report['source_market'] not in ('UK','IE') or report['target_market'] not in ('UK','IE') or report['source_currency'] != {'UK':'GBP','IE':'EUR'}[report['source_market']]:
        raise ValueError('INVALID_MARKET')
    for key, allowed in [('conflicts',CONFLICTS),('missing_evidence',MISSING)]:
        vals = report[key]
        if not isinstance(vals,list) or any(not isinstance(v,str) or v not in allowed for v in vals) or len(vals)!=len(set(vals)):
            raise ValueError('INVALID_EVIDENCE')
    status = 'REJECT_CONFLICT' if report['conflicts'] else 'REVIEW_REQUIRED' if report['missing_evidence'] else 'STRUCTURED_MATCH_CANDIDATE'
    if report['match_status'] != status or type(report['title_exact_match']) is not bool:
        raise ValueError('INVALID_STATUS')
    for key in ('asking_price_plus_shipping','illustrative_subtotal_eur'):
        value = report[key]
        if value is not None and (not isinstance(value,str) or not re.fullmatch(r'[0-9]{1,14}(?:\.[0-9]{1,2})?',value) or Decimal(value)<=0):
            raise ValueError('INVALID_AMOUNT')
    if report['asking_price_plus_shipping'] is None and report['illustrative_subtotal_eur'] is not None:
        raise ValueError('INVALID_SUBTOTAL')
    return json.dumps(report, sort_keys=True, separators=(',',':'), allow_nan=False)


class FixtureStore:
    """Only in-memory SQLite or a caller-owned disposable PostgreSQL temp table.
    Caller owns transaction boundaries; no credentials or persistent paths accepted.
    """
    def __init__(self, conn):
        self.conn = conn
        if isinstance(conn, sqlite3.Connection):
            if any(row[2] for row in conn.execute('PRAGMA database_list')):
                raise ValueError('DISK_DATABASE_FORBIDDEN')
            self.table='temp.phase3e_observations'; self.placeholder='?'
        else:
            # PostgreSQL branch is deliberately limited to the isolated CI database.
            info=conn.info
            if info.host not in ('127.0.0.1','localhost') or info.dbname!='phase3e_test' or info.user!='phase3e_test':
                raise ValueError('NON_TEST_DATABASE')
            self.table='pg_temp.phase3e_observations'; self.placeholder='%s'
        self.conn.execute(DDL)

    def save(self, report, *, fixture_id, observed_at, engine='RESELLING'):
        if not isinstance(fixture_id,str) or not re.fullmatch(r'fixture-[0-9]{1,8}',fixture_id): raise ValueError('INVALID_FIXTURE_ID')
        if engine!='RESELLING': raise ValueError('FBA_CONTRACT_NOT_IMPLEMENTED')
        from datetime import datetime
        if not isinstance(observed_at,str) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z',observed_at): raise ValueError('INVALID_TIMESTAMP')
        datetime.strptime(observed_at,'%Y-%m-%dT%H:%M:%SZ')
        evidence=canonical_evidence(report)
        key=hashlib.sha256(json.dumps([engine,fixture_id,observed_at,evidence],separators=(',',':')).encode()).hexdigest()
        p=','.join([self.placeholder]*5)
        cur=self.conn.execute(f'INSERT INTO {self.table} VALUES ({p}) ON CONFLICT (observation_id) DO NOTHING',(key,engine,fixture_id,observed_at,evidence))
        return cur.rowcount==1

    def history(self, fixture_id):
        if not isinstance(fixture_id,str) or not re.fullmatch(r'fixture-[0-9]{1,8}',fixture_id): raise ValueError('INVALID_FIXTURE_ID')
        rows=self.conn.execute(f'SELECT observed_at,evidence FROM {self.table} WHERE fixture_id={self.placeholder} ORDER BY observed_at,observation_id',(fixture_id,)).fetchall()
        return [{'observed_at':t,'evidence':json.loads(e)} for t,e in rows]


def demonstration():
    with sqlite3.connect(':memory:') as conn:
        store=FixtureStore(conn)
        args=dict(fixture_id='fixture-1',observed_at='2026-01-01T00:00:00Z')
        first=store.save(demo(),**args); duplicate=store.save(demo(),**args)
        return dict(phase='3.0E',mode='SYNTHETIC_IN_MEMORY_ONLY',inserted=int(first),duplicate_inserted=int(duplicate),history_count=len(store.history('fixture-1')),production_database_writes=0,browse_requests=0,purchase_recommendation=False,browse_collection_authorized=False,post_activation_authorized=False)

if __name__=='__main__': print(json.dumps(demonstration(),indent=2))
