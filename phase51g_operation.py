"""Deterministic offline daily pipeline; never connects to a provider or production."""
import argparse
import datetime as dt
import json
from pathlib import Path
from phase51b_research_plan import Campaign
from phase51b_campaign import simulate_job, identity
from phase51b_transport import DDL
from phase51c_retrieval import HistoryLedger, simulate_history
from phase51c_assessment import example, screen
from phase51d_storage import OfflineStore, record, timestamp
from phase51e_commercial import compare, demo
from phase51f_reporting import build, render, notification
from phase50g_notifications import Ledger

NOW=dt.datetime(2027,1,1,tzinfo=dt.timezone.utc)

def enqueue(report, outbox):
    ledger=Ledger(outbox); ledger.init()
    states=[ledger.enqueue(n) for n in report['notifications']]
    return {k:states.count(k) for k in ('INSERTED','DUPLICATE','IDENTITY_CONTENT_CONFLICT')}

def run(conn,outbox,campaign,now,*,simulated=True,history_raw=None):
    base=dict(provider_requests=0,emails_sent=0,production_writes=0,live_enabled=False,production_ready=False,purchases_enabled=False)
    if simulated is not True: return dict(base,status='LIVE_DISABLED')
    now=timestamp(now); plan=campaign.plan(now)
    if plan['status']!='OFFLINE_PLAN_READY': return dict(base,status=plan['status'])
    # Enforce disposable database identity before any ledger operation.
    store=OfflineStore(conn); ledger=HistoryLedger(conn)
    if now.microsecond: raise ValueError('Whole-second simulation timestamps required')
    job=plan['jobs'][0]['job_id']
    raw=Path('fixtures/phase51b/finder.json').read_bytes()
    d=simulate_job(ledger,campaign,now,job,raw)
    if d['status'] not in ('COMPLETE','DUPLICATE_BLOCKED'): return dict(base,status='RESEARCH_BLOCKED',discovery=d)
    product=example(now)
    raw_history=json.dumps({'tokensConsumed':1,'products':[product]}).encode() if history_raw is None else history_raw
    h=simulate_history(ledger,campaign,now,raw_history)
    if h['status'] not in ('COMPLETE','BUDGET_BLOCKED','NO_NEW_CANDIDATES'): return dict(base,status='RESEARCH_BLOCKED',discovery=d,history=h)
    # Rebuild from settled ledger records, not from uncommitted response bytes.
    catalog=ledger.catalog(campaign,now); history=ledger.history_catalog(campaign,now)
    expiry=campaign.end; source='campaign:'+identity(campaign)
    writes=[]; finance=[]
    def save(asin,kind,ref,collected,payload):
        p=dict(payload,asin=asin,marketplace='UK',evidence_kind='SIMULATED',commercial_eligible=False)
        writes.append(store.put(asin,kind,ref,collected,expiry,p))
        return record(asin,kind,ref,collected,expiry,p)
    for c in catalog['candidates']:
        stamp=dt.datetime.fromtimestamp(c['first_seen'],dt.timezone.utc)
        save(c['asin'],'DISCOVERY',source,stamp,{'first_seen':c['first_seen']})
    # Preserve the original settled collection timestamp across replay and days.
    with conn,conn.cursor() as c:
        c.execute("SELECT created,payload FROM public.keepa_commissioning_requests WHERE state='COMPLETE' AND fingerprint LIKE 'history:%%' AND created BETWEEN %s AND %s ORDER BY created,id",(int(campaign.start.timestamp()),int(now.timestamp())))
        settled=c.fetchall()
    latest={}
    for stamp,body in settled:
        p=json.loads(body)
        if p.get('mode')!='SIMULATED_HISTORY' or p.get('campaign')!=identity(campaign): continue
        for a in p['result']['assessments']:
            latest[a['asin']]=(dt.datetime.fromtimestamp(stamp,dt.timezone.utc),a)
    for asin,(collected,a) in sorted(latest.items()):
        save(asin,'HISTORY',source,collected,a)
        save(asin,'COMPETITION',source,collected,a)
        original=example(collected)
        if a!=screen(original,collected): continue
        for b in (500,1000):
            ref=source+':'+str(b)
            r=save(asin,'FINANCE',ref,collected,compare(original,demo(collected),collected,b))
            # Read back from store, verify digest/expiry and exact persisted payload.
            views=store.read(asin,now)
            if not any(v.get('payload')==json.loads(r['payload']) and v.get('source_ref')==ref and v.get('collected')==collected.isoformat() for v in views): raise RuntimeError('Evidence readback failed')
            finance.append(r)
    report=build(finance,now)
    missing=sorted(set(history['missing_asins']))
    if missing:
        report['notifications'].append(notification('EVIDENCE_GAP','UK:HISTORY',{'missing_asins':missing,'commercial_eligible':False},now.date().isoformat()))
    out=enqueue(report,outbox)
    unresolved=sum(s in ('CLAIMED','REVIEW_REQUIRED','MOCK_ACCEPTED') for s in Ledger(outbox).states().values())
    status='OFFLINE_OPERATION_READY' if not out['IDENTITY_CONTENT_CONFLICT'] and not unresolved else 'REPORT_REVIEW_REQUIRED'
    return dict(base,status=status,discovery=d,history=h,unique_candidates=catalog['unique_asins'],history_assessments=len(history['assessments']),missing_asins=history['missing_asins'],finance_records=len(finance),inserted=writes.count('INSERTED'),already_stored=writes.count('ALREADY_STORED'),outbox=out,unresolved_notifications=unresolved,report=report)

def connect():
    import psycopg2
    return psycopg2.connect(host='127.0.0.1',port=5432,dbname='keepatest',user='keepatest',password='keepatest')

def setup(conn, *, reset=False):
    OfflineStore(conn)
    with conn,conn.cursor() as c:
        c.execute(DDL)
        if reset:
            c.execute('TRUNCATE public.keepa_commissioning_requests')
            c.execute('DROP TABLE IF EXISTS public.phase51d_evidence')
        c.execute(Path('migrations/phase51d_evidence.sql').read_text())

def main():
    import sqlite3
    p=argparse.ArgumentParser(); p.add_argument('--output-dir',type=Path,required=True); a=p.parse_args(); a.output_dir.mkdir(exist_ok=True,parents=True)
    campaign=Campaign(NOW,NOW+dt.timedelta(days=30),['101','102'],True)
    from contextlib import closing
    with closing(connect()) as c:
        setup(c,reset=True)
        with closing(sqlite3.connect(a.output_dir/'outbox.sqlite')) as o: first=run(c,o,campaign,NOW)
        with closing(sqlite3.connect(a.output_dir/'outbox.sqlite')) as o: replay=run(c,o,campaign,NOW)
    if first['status']!='OFFLINE_OPERATION_READY' or first['finance_records']!=2 or replay['inserted']!=0 or replay['outbox']['DUPLICATE']!=first['outbox']['INSERTED']: raise RuntimeError('Integrated replay failed')
    (a.output_dir/'phase51g-report.json').write_text(json.dumps({'first':first,'replay':replay},indent=2)+'\n')
    (a.output_dir/'phase51g-preview.html').write_text(render(first['report']))
    print(first['status'])
if __name__=='__main__': main()
