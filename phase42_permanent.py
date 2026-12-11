"""Permanent synthetic-only operations. Explicit deployment and email gates.
No marketplace transport. Email claims are committed before transport, never retried automatically.
"""
import os, json, re
from datetime import datetime, timezone, timedelta
from contextlib import contextmanager
from collections import Counter
from collections.abc import Mapping
from uuid import uuid4
from phase42_operations import validate, report, digest, queue_rows, identity, INTERVALS, stamp
from secure_database import database_transaction
from brevo_reporting import send_report, configuration_status

SCHEMA='phase42_operational'
RECIPIENT='smartproductmonitor@gmail.com'
DDL=("CREATE TABLE IF NOT EXISTS phase42_operational.daily_check_budget (day TEXT PRIMARY KEY, used INTEGER NOT NULL CHECK(used BETWEEN 0 AND 5))",
     "CREATE TABLE IF NOT EXISTS phase42_operational.snapshots (day TEXT PRIMARY KEY, fingerprint TEXT NOT NULL, payload TEXT NOT NULL)",
     "CREATE TABLE IF NOT EXISTS phase42_operational.tasks (id TEXT PRIMARY KEY, due TEXT NOT NULL, priority TEXT NOT NULL, checks INTEGER NOT NULL DEFAULT 0)",
     "CREATE TABLE IF NOT EXISTS phase42_operational.outbox (id TEXT PRIMARY KEY, kind TEXT NOT NULL, period TEXT NOT NULL, subject TEXT NOT NULL, body TEXT NOT NULL, state TEXT NOT NULL CHECK(state IN ('PENDING','CLAIMED','ACCEPTED','UNCONFIRMED')), token TEXT, message_id TEXT)")

def enabled(env,key): return env.get(key)=='true'

def migrate(env=None):
    env=os.environ if env is None else env
    if not enabled(env,'PHASE42_MIGRATION_ENABLED'): raise PermissionError('MIGRATION_DISABLED')
    from psycopg import sql
    from secure_database import connection_parameters
    params={r:connection_parameters(r,env) for r in ('reader','ingestion','administrator')}
    if len({(v['host'].replace('-pooler.', '.'),v['dbname']) for v in params.values()})!=1: raise ValueError('DATABASE_SCOPE_MISMATCH')
    roles={r:v['user'] for r,v in params.items()}
    if len(set(roles.values()))!=3: raise ValueError('DISTINCT_ROLES_REQUIRED')
    with database_transaction('administrator',environ=env) as c:
        c.execute('SELECT pg_advisory_xact_lock(420042)')
        c.execute('CREATE SCHEMA IF NOT EXISTS phase42_operational')
        c.execute('REVOKE ALL ON SCHEMA phase42_operational FROM PUBLIC')
        for statement in DDL: c.execute(statement)
        c.execute('REVOKE ALL ON ALL TABLES IN SCHEMA phase42_operational FROM PUBLIC')
        for r in ('reader','ingestion'):
            ident=sql.Identifier(roles[r]); c.execute(sql.SQL('REVOKE ALL ON SCHEMA phase42_operational FROM {}').format(ident))
            c.execute(sql.SQL('GRANT USAGE ON SCHEMA phase42_operational TO {}').format(ident))
            c.execute(sql.SQL('REVOKE ALL ON ALL TABLES IN SCHEMA phase42_operational FROM {}').format(ident))
            c.execute(sql.SQL('GRANT SELECT ON ALL TABLES IN SCHEMA phase42_operational TO {}').format(ident))
            if r=='ingestion':
                c.execute(sql.SQL('GRANT INSERT ON ALL TABLES IN SCHEMA phase42_operational TO {}').format(ident))
                c.execute(sql.SQL('GRANT UPDATE ON phase42_operational.tasks, phase42_operational.outbox, phase42_operational.daily_check_budget TO {}').format(ident))
    return {'migration':'COMMITTED'}

@contextmanager
def pg_transaction(role,env):
    with database_transaction(role,environ=env) as c:
        if role=='ingestion': c.execute('SELECT pg_advisory_xact_lock(420042)')
        yield c

def query(c,sql,args=()): return c.execute(sql,args)

def row_values(row):
    # Both psycopg mapping rows and positional SQLite rows preserve SELECT order.
    return tuple(row.values()) if isinstance(row, Mapping) else tuple(row)

def unpack(row):
    day,fp,raw=row_values(row); r=json.loads(raw); validate(r)
    if digest(r)!=fp: raise ValueError('SNAPSHOT_INTEGRITY')
    return day,r

def enqueue(c,kind,period,body):
    ident=digest([kind,period]); subject='Amazon Monitor — synthetic '+kind+' report'
    query(c,"INSERT INTO phase42_operational.outbox(id,kind,period,subject,body,state) VALUES (%s,%s,%s,%s,%s,'PENDING') ON CONFLICT(id) DO NOTHING",(ident,kind,period,subject,body))

def aggregate(c,start,end):
    days=[]; counts=Counter()
    for row in query(c,'SELECT day,fingerprint,payload FROM phase42_operational.snapshots WHERE day >= %s AND day < %s ORDER BY day',(start,end)).fetchall():
        day,r=unpack(row); days.append(day);counts.update(r['counts'])
    return {'days':days,'decision_occurrences':dict(counts),'missing_days':(datetime.fromisoformat(end)-datetime.fromisoformat(start)).days-len(days)}

def persist(c,r,now,*,enhanced=False):
    validate(r);stamp(now);day=now.date().isoformat(); fp=digest(r)
    last=query(c,'SELECT MAX(day) FROM phase42_operational.snapshots').fetchone()
    last=row_values(last)[0]
    if last and last>day: raise ValueError('CLOCK_REGRESSION')
    old=query(c,'SELECT fingerprint FROM phase42_operational.snapshots WHERE day=%s',(day,)).fetchone()
    if old and row_values(old)[0]!=fp: raise ValueError('DAILY_SNAPSHOT_CONFLICT')
    query(c,'INSERT INTO phase42_operational.snapshots VALUES (%s,%s,%s) ON CONFLICT(day) DO NOTHING',(day,fp,json.dumps(r,sort_keys=True,allow_nan=False)))
    for row in queue_rows(r):
        k,*_=identity(row); p='REJECTED' if row['status']=='REJECTED' else 'REVIEW'
        query(c,'INSERT INTO phase42_operational.tasks(id,due,priority) VALUES (%s,%s,%s) ON CONFLICT(id) DO NOTHING',(k,(now.date()+timedelta(days=INTERVALS[p])).isoformat(),p))
    # Persistent UTC daily allowance, protected by the same transaction lock.
    # Legacy snapshots lack accounting: conservatively reserve all five checks.
    query(c,'INSERT INTO phase42_operational.daily_check_budget(day,used) VALUES (%s,%s) ON CONFLICT(day) DO NOTHING',(day,5 if old else 0))
    used=row_values(query(c,'SELECT used FROM phase42_operational.daily_check_budget WHERE day=%s',(day,)).fetchone())[0]
    checked=0
    for row in query(c,'SELECT id,priority FROM phase42_operational.tasks WHERE due <= %s ORDER BY due,id LIMIT %s',(day,5-used)).fetchall():
        k,p=row_values(row)
        query(c,'UPDATE phase42_operational.tasks SET due=%s,checks=checks+1 WHERE id=%s',((now.date()+timedelta(days=INTERVALS[p])).isoformat(),k));checked+=1
    if checked:
        query(c,'UPDATE phase42_operational.daily_check_budget SET used=used+%s WHERE day=%s',(checked,day))
    prefix='SYNTHETIC OFFLINE ONLY. No verified opportunities, no purchasing, no live provider refresh.\n'
    if enhanced:
        from phase43h_operations import operational_health, format_report
        health=operational_health(c,day)
        body=lambda kind,period,payload:format_report(kind,period,payload,health)
    else:
        body=lambda kind,period,payload:prefix+json.dumps(payload,sort_keys=kind!='system')
    enqueue(c,'daily',day,body('daily',day,{'day':day,'decisions':r['counts']}))
    enqueue(c,'system',digest(r['remaining_gates']),body('system',digest(r['remaining_gates']),r['remaining_gates']))
    monday=now.date()-timedelta(days=now.weekday()); start=(monday-timedelta(days=7)).isoformat(); end=monday.isoformat()
    weekly=aggregate(c,start,end)
    if weekly['days']:enqueue(c,'weekly',start,body('weekly',start,weekly))
    return {'day':day,'new_snapshot':not bool(old),'synthetic_checks':checked,'weekly':weekly}

def deliver_one(tx,env,sender=send_report):
    if not enabled(env,'PHASE42_EMAIL_ENABLED'):return 'DISABLED'
    if env.get('REPORT_RECIPIENT_EMAIL')!=RECIPIENT or not all(configuration_status(env).values()):raise ValueError('EMAIL_CONFIGURATION_INVALID')
    token=uuid4().hex
    with tx('ingestion') as c:
        row=query(c,"SELECT id,subject,body FROM phase42_operational.outbox WHERE state='PENDING' ORDER BY period,id LIMIT 1").fetchone()
        if not row:return 'EMPTY'
        ident,subject,body=row_values(row)
        if not body.startswith('SYNTHETIC OFFLINE ONLY.'):raise ValueError('UNSAFE_EMAIL')
        result=query(c,"UPDATE phase42_operational.outbox SET state='CLAIMED',token=%s WHERE id=%s AND state='PENDING'",(token,ident))
        if result.rowcount!=1:raise RuntimeError('CLAIM_CONFLICT')
    # If process or commit fails, CLAIMED is never automatically resent.
    state='UNCONFIRMED'; message_id=None
    try:
        result=sender(subject,body,env=env)
        if result.get('accepted') is True and isinstance(result.get('message_id'),str) and 0<len(result['message_id'])<=512:
            state='ACCEPTED';message_id=result['message_id']
    except Exception: pass
    with tx('ingestion') as c:
        result=query(c,"UPDATE phase42_operational.outbox SET state=%s,message_id=%s WHERE id=%s AND token=%s AND state='CLAIMED'",(state,message_id,ident,token))
        if result.rowcount!=1:raise RuntimeError('FINALIZATION_CONFLICT')
    return state

def latest(c):
    row=query(c,'SELECT day,fingerprint,payload FROM phase42_operational.snapshots ORDER BY day DESC LIMIT 1').fetchone()
    if not row:return None
    day,r=unpack(row)
    return {'day':day,'recommendations':r,'tasks':[row_values(x) for x in query(c,'SELECT id,due,priority,checks FROM phase42_operational.tasks ORDER BY id').fetchall()],'outbox':[row_values(x) for x in query(c,'SELECT kind,period,state FROM phase42_operational.outbox ORDER BY kind,period').fetchall()]}

def run(env=None):
    env=os.environ if env is None else env
    if not enabled(env,'PHASE42_STORAGE_ENABLED'):return {'status':'DISABLED'}
    tx=lambda role:pg_transaction(role,env)
    with tx('ingestion') as c: result=persist(c,report(),datetime.now(timezone.utc).replace(microsecond=0),enhanced=enabled(env,'PHASE43H_REPORTING_ENABLED'))
    result['email']=[deliver_one(tx,env) for _ in range(3)] if enabled(env,'PHASE42_EMAIL_ENABLED') else ['DISABLED']
    return result

def render(st):
    if not enabled(os.environ,'PHASE42_DASHBOARD_ENABLED'):
        st.caption('Permanent synthetic reporting disabled.');return
    try:
        with pg_transaction('reader',os.environ) as c:data=latest(c)
        if not data:st.info('No stored snapshots yet.');return
        st.caption('Stored synthetic snapshot: '+data['day']+' UTC. Not live marketplace evidence.')
        st.write(data['recommendations']['counts']);st.dataframe([dict(kind=k,period=p,state=s) for k,p,s in data['outbox']]);st.dataframe([dict(id=i,due=d,priority=p,checks=n) for i,d,p,n in data['tasks']])
    except Exception:st.warning('Permanent reporting unavailable. Check reader configuration and migration.')
    try:
        from phase43h_operations import operational_health
        with pg_transaction('reader',os.environ) as c: health=operational_health(c,datetime.now(timezone.utc).date().isoformat())
        st.caption('Phase 4.3H — Read-only operational health (UTC; synthetic research)')
        st.write(health)
        if health['missing_completed_days']: st.warning('Missing observation dates; no historical backfill.')
        if health['reconciliation_required']: st.warning('Uncertain email records require reconciliation; no automatic resend.')
    except Exception:st.warning('Operational health unavailable; existing reporting is unchanged.')

if __name__=='__main__':
    import sys
    print(json.dumps(migrate() if sys.argv[1:]==['migrate'] else run() if not sys.argv[1:] else {'status':'INVALID_COMMAND'},indent=2))
