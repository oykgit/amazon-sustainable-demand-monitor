"""One-time production ledger verification; no provider calls, all writes rolled back."""
import os, json, uuid, datetime
from urllib.parse import urlsplit, parse_qs
import psycopg2

TABLE = 'public.keepa_commissioning_requests'

def connect(name):
    url = os.environ.get(name, '')
    p = urlsplit(url)
    if p.scheme not in ('postgres','postgresql') or not p.hostname or not p.hostname.endswith('.neon.tech') or p.path != '/neondb':
        raise ValueError('INVALID_NEON_CONNECTION_CONFIGURATION')
    if parse_qs(p.query).get('sslmode', ['require'])[-1] not in ('require','verify-ca','verify-full'):
        raise ValueError('TLS_REQUIRED')
    return psycopg2.connect(url, sslmode='verify-full', sslrootcert='/etc/ssl/certs/ca-certificates.crt', connect_timeout=15, options='-c statement_timeout=15000 -c lock_timeout=5000 -c search_path=public')

def require(condition, reason="CHECK_FAILED"):
    if not condition: raise RuntimeError(reason)

def denied(c, sql):
    c.execute('SAVEPOINT denial_probe')
    try:
        c.execute(sql)
    except psycopg2.Error as exc:
        require(exc.pgcode == '42501')
    else:
        raise RuntimeError('UNEXPECTED_PERMISSION')
    finally:
        c.execute('ROLLBACK TO SAVEPOINT denial_probe')
        c.execute('RELEASE SAVEPOINT denial_probe')

def identity(c, role, report):
    report['stage'] = role + '_identity'
    c.execute('SELECT current_user, current_database(), current_schema()')
    row = c.fetchone()
    report['role_matches'] = bool(row and row[0] == role)
    report['database_matches'] = bool(row and row[1] == 'neondb')
    report['schema_matches'] = bool(row and row[2] == 'public')
    require(report['role_matches'], 'ROLE_MISMATCH')
    require(report['database_matches'], 'DATABASE_MISMATCH')
    require(report['schema_matches'], 'SCHEMA_MISMATCH')
    report['stage'] = role + '_tls'
    c.execute('SELECT ssl FROM pg_stat_ssl WHERE pid=pg_backend_pid()')
    report['backend_tls_verified'] = c.fetchone() == (True,)
    require(report['backend_tls_verified'], 'BACKEND_TLS_NOT_VERIFIED')

def run(report):
    eid='phase51b-probe-'+uuid.uuid4().hex
    report['stage']='ingestion_connect'
    conn=connect('DATABASE_INGESTION_URL')
    try:
        with conn.cursor() as c:
            identity(c,'monitor_ingestion',report); report['ingestion_identity']=True
            report['stage']='ingestion_lock'
            c.execute('LOCK TABLE '+TABLE+' IN EXCLUSIVE MODE'); report['exclusive_lock']=True
            report['stage']='ingestion_transaction'
            c.execute('INSERT INTO '+TABLE+' (id,day,fingerprint,created,reserved,state) VALUES (%s,%s,%s,%s,12,\'CLAIMED\')',(eid,datetime.datetime.now(datetime.timezone.utc).date(),eid,int(datetime.datetime.now(datetime.timezone.utc).timestamp())))
            c.execute('UPDATE '+TABLE+" SET actual=11,state='COMPLETE',payload='{}' WHERE id=%s AND state='CLAIMED'",(eid,)); require(c.rowcount==1)
            c.execute('SELECT reserved,actual,state FROM '+TABLE+' WHERE id=%s',(eid,)); require(c.fetchone()==(12,11,'COMPLETE')); report['ingestion_transaction']=True
            report['stage']='ingestion_denial'
            denied(c,'DELETE FROM '+TABLE+' WHERE false'); denied(c,'TRUNCATE '+TABLE); report['ingestion_destructive_denied']=True
    finally:
        conn.rollback(); conn.close()
    report['stage']='reader_connect'
    conn=connect('DATABASE_READER_URL')
    try:
        with conn.cursor() as c:
            identity(c,'monitor_reader',report); report['reader_identity']=True
            report['stage']='rollback_verification'
            c.execute('SELECT count(*) FROM '+TABLE+' WHERE id=%s',(eid,)); require(c.fetchone()==(0,)); report['rollback_verified']=True
            report['stage']='reader_denial'
            denied(c,'INSERT INTO '+TABLE+' (id) SELECT id FROM '+TABLE+' WHERE false')
            denied(c,'UPDATE '+TABLE+' SET state=state WHERE false'); denied(c,'DELETE FROM '+TABLE+' WHERE false'); denied(c,'TRUNCATE '+TABLE); report['reader_writes_denied']=True
    finally:
        conn.rollback(); conn.close()

if __name__=='__main__':
    report={'status':'BLOCKED','provider_requests':0,'live_enabled':False,'production_ready':False}
    try:
        run(report); report['status']='PRODUCTION_LEDGER_CONNECTION_VERIFIED'
    except Exception as exc:
        report['error_type']=type(exc).__name__
        report['sqlstate']=getattr(exc,'pgcode',None)
        if type(exc) is RuntimeError and str(exc) in {'CHECK_FAILED','UNEXPECTED_PERMISSION','ROLE_MISMATCH','DATABASE_MISMATCH','SCHEMA_MISMATCH','BACKEND_TLS_NOT_VERIFIED'}:
            report['reason']=str(exc)
    finally:
        with open('phase51b-production-report.json','w') as f: json.dump(report,f,indent=2)
        print(json.dumps(report,indent=2))
    raise SystemExit(report['status']!='PRODUCTION_LEDGER_CONNECTION_VERIFIED')
