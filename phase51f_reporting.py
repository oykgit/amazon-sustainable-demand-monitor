"""Offline commercial report previews; never sends email or connects to production."""
import argparse
import datetime as dt
import html
import json
import sqlite3
from pathlib import Path
from phase51d_storage import record, view, timestamp
from phase51e_commercial import compare, demo, example
from phase50g_notifications import Ledger, brevo_preview, mock_send
from phase44d_reporting import digest


def notification(kind,key,payload,period=None):
    identity=dict(kind=kind,key=key,period=period,mode='SYNTHETIC_OFFLINE_ONLY')
    if period is None: identity['payload']=payload
    return dict(notification_id=digest(identity),kind=kind,key=key,period=period,
                subject=f'[SIMULATED / NOT SENT] {kind} — {key}',payload=payload,delivery_status='PREVIEW_ONLY')


def build(rows,now):
    now=timestamp(now); day=now.date(); week=day.isocalendar()
    candidates=[]; withheld=0; seen=set(); slots=set()
    for row in rows:
        if row['id'] in seen: raise ValueError('Duplicate evidence input')
        seen.add(row['id']); v=view(row,now)
        if v['payload'] is None: withheld+=1; continue
        p=v['payload']
        if row['kind']!='FINANCE' or p.get('evidence_kind')!='SIMULATED' or p.get('commercial_eligible') is not False or p.get('purchases_enabled') is not False or p.get('asin')!=row['asin'] or p.get('marketplace')!='UK': raise ValueError('Unsafe evidence')
        slot=(p['asin'],p.get('budget_eur'))
        if slot in slots: raise ValueError('Ambiguous evidence snapshot')
        slots.add(slot)
        options=[]
        for o in p['options']:
            expired='valid_until' in o and day>dt.date.fromisoformat(o['valid_until'])
            options.append(dict(quote_id=o['quote_id'],strategy=o.get('strategy'),fulfilment=o.get('fulfilment'),status='EXPIRED_QUOTE' if expired else o['status'],initial_envelope_eur=None if expired else o.get('initial_envelope_eur'),annual=None if expired else o.get('annual'),missing=o.get('missing',[]),reasons=o.get('reasons',[]),budget_eligible=not expired and o.get('budget_eligible') is True))
        preferred=next((o['quote_id'] for o in options if o['quote_id']==p['preferred_option'] and o['budget_eligible'] and o['status']=='SIMULATED_QUOTE_ELIGIBLE'),None)
        candidates.append(dict(asin=p['asin'],budget_eur=p.get('budget_eur'),preferred_simulated_option=preferred,options=options,history_missing=p['history']['missing_evidence'],source_ref=v['source_ref'],collected=v['collected'],expires=v['expires'],commercial_eligible=False,customer_intelligence={'status':'NOT_IMPLEMENTED','reviews_analysed':None,'recommendations':None}))
    candidates.sort(key=lambda c:(c['asin'],c['budget_eur'] or 0))
    summary=dict(mode='SYNTHETIC_OFFLINE_ONLY',candidates=candidates,withheld_records=withheld,actual_profit_eur=None,actual_token_usage=None,actual_provider_requests=0,live_authorized=False,production_ready=False,scheduler_status='NOT_VERIFIED',customer_intelligence_status='NOT_IMPLEMENTED')
    ns=[notification('DAILY_SUMMARY','UK',summary,day.isoformat()),notification('WEEKLY_SUMMARY','UK',dict(summary,aggregation='CURRENT_SNAPSHOT_ONLY'),f'{week.year}-W{week.week:02d}')]
    for c in candidates:
        key=f"{c['asin']}:{c['budget_eur']}"
        if c['preferred_simulated_option']: ns.append(notification('OPPORTUNITY_REVIEW',key,c,day.isoformat()))
        ns.append(notification('EVIDENCE_GAP',key,dict(missing=c['history_missing'],customer_intelligence=c['customer_intelligence'],options=[dict(quote_id=o['quote_id'],status=o['status'],missing=o['missing']) for o in c['options']]),day.isoformat()))
        rejected=[o for o in c['options'] if o['status'] in ('REJECTED','EXCLUDED_INGESTIBLE','EXPIRED_QUOTE')]
        if rejected: ns.append(notification('REJECTION_NOTICE',key,{'options':rejected},day.isoformat()))
    ns.append(notification('SYSTEM_WARNING','UK',{'scheduler':'NOT_VERIFIED','provider':'DISABLED','delivery':'MOCK_ONLY','withheld_records':withheld},day.isoformat()))
    return dict(status='OFFLINE_COMMERCIAL_REPORTING_READY',as_of=now.isoformat(),summary=summary,notifications=ns,emails_sent=0,provider_requests=0,production_database_writes=0,live_enabled=False,production_ready=False)


def render(report):
    e=html.escape
    return '<!doctype html><html lang="en"><meta charset="utf-8"><title>Amazon Monitor reporting preview</title><style>body{font:16px system-ui;max-width:1000px;margin:32px auto;padding:16px;background:#f4f6fa;color:#17283f}header{background:#17283f;color:white;padding:24px;border-radius:12px}section{background:white;padding:20px;margin:16px 0;border-radius:10px}pre{white-space:pre-wrap;overflow-wrap:anywhere;font-size:13px}</style><header><h1>Commercial reporting preview</h1><p>SIMULATED / NOT SENT — no purchasing authorization</p></header>'+''.join('<section><h2>'+e(n['subject'])+'</h2><pre>'+e(json.dumps(n['payload'],indent=2,ensure_ascii=False))+'</pre></section>' for n in report['notifications'])+'</html>'


def fixture(now):
    return [record('TEST000001','FINANCE',f'fixture:phase51f:{b}',now,now+dt.timedelta(days=7),compare(example(now),demo(now),now,b)) for b in (500,1000)]


def rehearsal(report,db):
    with sqlite3.connect(db) as c:
        l=Ledger(c); l.init(); first=[l.enqueue(n) for n in report['notifications']]
    with sqlite3.connect(db) as c:
        l=Ledger(c); replay=[l.enqueue(n) for n in report['notifications']]; key=report['notifications'][0]['notification_id']; accepted=mock_send(l,key,lambda p,k:'mock-'+k); delivered=l.reconcile_mock_delivery(key,'mock-'+key); blocked=mock_send(l,key,lambda p,k:'mock-'+k)
    if set(first)!={'INSERTED'} or set(replay)!={'DUPLICATE'} or accepted!='MOCK_ACCEPTED' or not delivered or blocked!='NOT_CLAIMED': raise RuntimeError('Rehearsal failed; use a fresh output directory')
    return dict(enqueued=len(first),duplicates_suppressed=len(replay),mock_deliveries=1,actual_deliveries=0,replay_claim_blocked=True)


def main():
    p=argparse.ArgumentParser(); p.add_argument('--output-dir',type=Path,required=True); a=p.parse_args(); a.output_dir.mkdir(parents=True,exist_ok=True)
    now=dt.datetime(2026,12,16,tzinfo=dt.timezone.utc); report=build(fixture(now),now)
    report['rehearsal']=rehearsal(report,a.output_dir/'outbox.sqlite')
    (a.output_dir/'phase51f-report.json').write_text(json.dumps(report,indent=2)+'\n')
    (a.output_dir/'phase51f-preview.html').write_text(render(report))
    (a.output_dir/'phase51f-email-previews.json').write_text(json.dumps([brevo_preview(n) for n in report['notifications']],indent=2)+'\n')
    print(report['status'])
if __name__=='__main__': main()
