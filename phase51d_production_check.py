"""Manually commissioned, rollback-only Neon check. No provider access."""
import datetime as dt
import json
import os
import uuid
from urllib.parse import urlsplit
from phase51b_production_check import connect, identity, denied, require
from phase51d_storage import record, view

TABLE = 'public.phase51d_evidence'
PRIVILEGES = ('SELECT','INSERT','UPDATE','DELETE','TRUNCATE','REFERENCES','TRIGGER')


def endpoint(name):
    p = urlsplit(os.environ.get(name,''))
    host = p.hostname or ''
    return host.replace('-pooler.', '.', 1), p.port or 5432, p.path


def permissions(c):
    for role in ('monitor_ingestion','monitor_reader','monitor_delivery'):
        for privilege in PRIVILEGES:
            expected = (role == 'monitor_ingestion' and privilege in ('SELECT','INSERT')) or (role == 'monitor_reader' and privilege == 'SELECT')
            c.execute('SELECT has_table_privilege(%s,%s,%s), has_table_privilege(%s,%s,%s)', (role,TABLE,privilege,role,TABLE,privilege+' WITH GRANT OPTION'))
            require(c.fetchone() == (expected,False), 'PRIVILEGE_MISMATCH')


def run(report):
    report['stage']='endpoint_match'
    require(endpoint('DATABASE_INGESTION_URL') == endpoint('DATABASE_READER_URL'), 'ENDPOINT_MISMATCH')
    now=dt.datetime.now(dt.timezone.utc)
    r=record('TEST000001','DISCOVERY','commissioning:'+uuid.uuid4().hex,now,now+dt.timedelta(minutes=5),{'asin':'TEST000001','marketplace':'UK','evidence_kind':'SIMULATED','commercial_eligible':False})
    report['stage']='ingestion_connect'
    conn=connect('DATABASE_INGESTION_URL')
    try:
        with conn.cursor() as c:
            identity(c,'monitor_ingestion',report)
            report['ingestion_identity']=True
            report['stage']='privilege_matrix'
            permissions(c)
            report['privilege_matrix_verified']=True
            report['stage']='insert_probe'
            c.execute('INSERT INTO '+TABLE+' (id,asin,kind,source_ref,collected,expires,payload,digest) VALUES (%(id)s,%(asin)s,%(kind)s,%(source_ref)s,%(collected)s,%(expires)s,%(payload)s,%(digest)s)',r)
            require(c.rowcount==1,'INSERT_FAILED')
            c.execute('SELECT id,asin,kind,source_ref,collected,expires,payload,digest FROM '+TABLE+' WHERE id=%s',(r['id'],))
            result=dict(zip(('id','asin','kind','source_ref','collected','expires','payload','digest'),c.fetchone()))
            require(result==r,'ROUNDTRIP_FAILED')
            require(view(result,now)['status']=='SIMULATED_EVIDENCE','VIEW_FAILED')
            require(view(result,r['expires'])['payload'] is None,'EXPIRY_FAILED')
            report['insert_read_expiry_verified']=True
            report['stage']='ingestion_denial'
            for sql in ('UPDATE '+TABLE+' SET payload=payload WHERE false','DELETE FROM '+TABLE+' WHERE false','TRUNCATE '+TABLE):
                denied(c,sql)
            report['ingestion_mutations_denied']=True
    finally:
        try: conn.rollback()
        finally: conn.close()
    report['stage']='reader_connect'
    conn=connect('DATABASE_READER_URL')
    try:
        with conn.cursor() as c:
            identity(c,'monitor_reader',report)
            report['reader_identity']=True
            report['stage']='rollback_verification'
            c.execute('SELECT count(*) FROM '+TABLE+' WHERE id=%s',(r['id'],))
            require(c.fetchone()==(0,), 'ROLLBACK_FAILED')
            report['rollback_verified']=True
            report['stage']='reader_denial'
            for sql in ('INSERT INTO '+TABLE+' (id) SELECT id FROM '+TABLE+' WHERE false','UPDATE '+TABLE+' SET payload=payload WHERE false','DELETE FROM '+TABLE+' WHERE false','TRUNCATE '+TABLE):
                denied(c,sql)
            report['reader_writes_denied']=True
    finally:
        try: conn.rollback()
        finally: conn.close()


def main():
    report={'status':'BLOCKED','provider_requests':0,'live_enabled':False,'production_ready':False}
    try:
        run(report)
        report['status']='PRODUCTION_EVIDENCE_STORAGE_VERIFIED'
    except Exception as exc:
        report['error_type']=type(exc).__name__
        report['sqlstate']=getattr(exc,'pgcode',None)
        if type(exc) is RuntimeError and str(exc) in {'ENDPOINT_MISMATCH','PRIVILEGE_MISMATCH','INSERT_FAILED','ROUNDTRIP_FAILED','VIEW_FAILED','EXPIRY_FAILED','ROLLBACK_FAILED','CHECK_FAILED','UNEXPECTED_PERMISSION','ROLE_MISMATCH','DATABASE_MISMATCH','SCHEMA_MISMATCH','CLIENT_TLS_NOT_VERIFIED'}:
            report['reason']=str(exc)
    with open('phase51d-production-report.json','w') as f: json.dump(report,f,indent=2)
    print(json.dumps(report,indent=2))
    return int(report['status']!='PRODUCTION_EVIDENCE_STORAGE_VERIFIED')

if __name__=='__main__':
    raise SystemExit(main())
