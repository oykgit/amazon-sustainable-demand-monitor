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

def require(condition):
    if not condition: raise RuntimeError('CHECK_FAILED')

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

def identity(c, role):
    c.execute('SELECT current_user, current_database(), current_schema()')
    require(c.fetchone() == (role,'neondb','public'))
    c.execute('SELECT ssl FROM pg_stat_ssl WHERE pid=pg_backend_pid()')
    require(c.fetchone() == (True,))

def run(report):
    eid='phase51b-probe-'+uuid.uuid4().hex
    conn=connect('DATABASE_INGESTION_URL')
    try:
        with conn.cursor() as c:
            identity(c,'monitor_ingestion'); report['ingestion_identity']=True
            c.execute('LOCK TABLE '+TABLE+' IN EXCLUSIVE MODE'); report['exclusive_lock']=True
            c.execute('INSERT INTO '+TABLE+' (id,day,fingerprint,created,reserved,state) VALUES (%s,%s,%s,%s,12,\'CLAIMED\')',(eid,datetime.datetime.now(datetime.timezone.utc).date(),eid,int(datetime.datetime.now(datetime.timezone.utc).timestamp())))
            c.execute('UPDATE '+TABLE+" SET actual=11,state='COMPLETE',payload='{}' WHERE id=%s AND state='CLAIMED'",(eid,)); require(c.rowcount==1)
            c.execute('SELECT reserved,actual,state FROM '+TABLE+' WHERE id=%s',(eid,)); require(c.fetchone()==(12,11,'COMPLETE')); report['ingestion_transaction']=True
            denied(c,'DELETE FROM '+TABLE+' WHERE false'); denied(c,'TRUNCATE '+TABLE); report['ingestion_destructive_denied']=True
    finally:
        conn.rollback(); conn.close()
    conn=connect('DATABASE_READER_URL')
    try:
        with conn.cursor() as c:
            identity(c,'monitor_reader'); report['reader_identity']=True
            c.execute('SELECT count(*) FROM '+TABLE+' WHERE id=%s',(eid,)); require(c.fetchone()==(0,)); report['rollback_verified']=True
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
    finally:
        with open('phase51b-production-report.json','w') as f: json.dump(report,f,indent=2)
        print(json.dumps(report,indent=2))
    raise SystemExit(report['status']!='PRODUCTION_LEDGER_CONNECTION_VERIFIED')
