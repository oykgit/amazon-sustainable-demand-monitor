"""Offline report and alert outbox. No email, provider or commercial DB access."""
import argparse
import datetime as dt
import hashlib
import html
import json
from pathlib import Path
from phase44b_opportunities import build_report, FLAGS, ZERO, require
from phase44c_strategy import build_strategy

MODE = 'SYNTHETIC_OFFLINE_ONLY'

def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()).hexdigest()

def build_reports(products, operations, scenarios, health, ledger=None):
    require(health.get('mode') == MODE and all(health.get(k) is False for k in FLAGS), 'Unsafe reporting scope')
    require(all(type(health.get(k)) is int and health[k] == 0 for k in ZERO), 'Unsafe activity counters')
    day = dt.date.fromisoformat(health['report_date'])
    require(day >= dt.date.fromisoformat(products['as_of']), 'Report predates evidence')
    require(health.get('scheduler_status') in ('NOT_VERIFIED','SIMULATED_FAILURE','SIMULATED_HEALTHY'), 'Invalid health evidence')
    require(health.get('provider_status') in ('NOT_CONFIGURED','SIMULATED_FAILURE'), 'Invalid provider evidence')
    if ledger is None: ledger = {'version':1,'mode':MODE,'prepared_ids':[]}
    require(ledger.get('version') == 1 and ledger.get('mode') == MODE, 'Invalid ledger')
    ids = ledger.get('prepared_ids'); require(isinstance(ids,list) and all(isinstance(x,str) and len(x)==64 and all(c in '0123456789abcdef' for c in x) for x in ids) and len(set(ids))==len(ids), 'Invalid ledger identities')
    seen=set(ids)
    b=build_report(products,operations); c=build_strategy(products,operations,scenarios)
    strategies={p['product_id']:p for p in c['products']}
    opportunities=[]; gaps=[]; rejected=[]
    for p in b['products']:
        s=strategies[p['product_id']]
        if p['status']=='SIMULATED_QUALIFIED':
            opportunities.append({'product_id':p['product_id'],'name':p['name'],'rank':p['rank'],'metrics':p['metrics'],'recommendations':s['recommendations'],'evidence_kind':'SIMULATED','purchase_authorized':False})
            for budget,r in s['recommendations'].items():
                if not r['comparison_complete'] or r['status']!='SIMULATED_PREFERENCE':
                    gaps.append({'product_id':p['product_id'],'name':p['name'],'budget_eur':int(budget),'reason':'Strategy comparison incomplete or no preferred model'})
        elif p['status']=='PENDING_EVIDENCE': gaps.append({'product_id':p['product_id'],'name':p['name'],'reason':'; '.join(p['missing_evidence'])})
        else: rejected.append({'product_id':p['product_id'],'name':p['name'],'reasons':p['rejection_reasons']})
    iso=day.isocalendar(); week=f'{iso.year}-W{iso.week:02d}'
    summary={'counts':b['counts'],'opportunities':opportunities,'evidence_gaps':gaps,'rejected':rejected,'evidence_as_of':b['as_of'],'verified_live_opportunities':0,'actual_sales':None,'actual_profit_eur':None}
    candidates=[]
    def add(kind, key, payload, period=None):
        identity={'mode':MODE,'kind':kind,'key':key,'period':period}
        # Reports once per period; alerts once per unchanged content across periods.
        if period is None: identity['payload']=payload
        candidates.append({'notification_id':digest(identity),'kind':kind,'key':key,'period':period,'subject':f'[SIMULATED / NOT SENT] {kind.replace("_"," ").title()} — {key}','payload':payload,'delivery_status':'PREVIEW_ONLY'})
    add('DAILY_SUMMARY','Amazon UK',summary,day.isoformat())
    add('WEEKLY_SUMMARY','Amazon UK',{'snapshot':summary,'history_available':False,'note':'Single evidence snapshot; no weekly trend or cumulative sales inferred'},week)
    for p in opportunities:
        add('OPPORTUNITY_REVIEW',p['product_id'],p)
    for g in gaps: add('EVIDENCE_GAP',g['product_id'],g)
    for p in rejected: add('REJECTION_NOTICE',p['product_id'],p)
    for k in ('scheduler_status','provider_status'):
        if health[k]!='SIMULATED_HEALTHY': add('SYSTEM_WARNING',k,{'status':health[k],'evidence_kind':'SIMULATED' if health[k].startswith('SIMULATED') else 'UNVERIFIED','note':'Not a live health check'})
    out=[]; suppressed=[]
    for n in candidates:
        if n['notification_id'] in seen: suppressed.append(n['notification_id'])
        else: out.append(n); seen.add(n['notification_id'])
    newledger={'version':1,'mode':MODE,'prepared_ids':sorted(seen)}
    return {'phase':'4.4D','status':'OFFLINE_REPORTING_READY','mode':MODE,'report_date':day.isoformat(),'marketplace':'Amazon UK','summary':summary,'notifications':out,'prepared_count':len(out),'suppressed_count':len(suppressed),'suppressed_ids':suppressed,'email_delivery_enabled':False,'emails_sent':0,'verified_live_opportunities':0,**dict.fromkeys(FLAGS,False),**dict.fromkeys(ZERO,0),'remaining_gates':['PERSISTENT_SHARED_OUTBOX','LIVE_EVIDENCE','EMAIL_DELIVERY_AUTHORIZATION','PERMANENT_SCHEDULER_VALIDATION','RENDER_INTEGRATION']},newledger

def render(report):
    e=lambda v:html.escape(str(v),quote=True)
    cards=''.join(f'<section><h2>{e(n["subject"])}</h2><p>{e(n["delivery_status"])} · {e(n["notification_id"][:12])}</p><pre>{e(json.dumps(n["payload"],indent=2,ensure_ascii=False))}</pre></section>' for n in report['notifications'])
    return f'<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>4.4D reporting preview</title><style>body{{font:16px system-ui;background:#f4f7fa;color:#203449;margin:24px;max-width:1000px}}header{{background:#19344b;color:white;padding:22px;border-radius:12px}}section{{background:white;padding:18px;margin:12px 0;border-radius:8px}}pre{{white-space:pre-wrap;overflow-wrap:anywhere;font-size:13px}}h2{{font-size:18px}}</style><header><h1>Amazon Monitor | 4.4D</h1><p>SIMULATED OFFLINE ONLY · Amazon UK · {e(report["report_date"])}</p><p>{report["prepared_count"]} previews prepared · {report["suppressed_count"]} duplicates suppressed · 0 emails sent</p></header>{cards}<footer>Weekly snapshot is not a trend. No real opportunities, commercial emails or purchase authorization.</footer></html>'

def main():
    p=argparse.ArgumentParser()
    for k in ('products','operations','scenarios','health','output-dir'): p.add_argument('--'+k,type=Path,required=True)
    p.add_argument('--prior-ledger',type=Path); a=p.parse_args()
    inputs=[json.loads(x.read_text()) for x in (a.products,a.operations,a.scenarios,a.health)]
    prior=json.loads(a.prior_ledger.read_text()) if a.prior_ledger else None
    report,ledger=build_reports(*inputs,prior)
    a.output_dir.mkdir(parents=True,exist_ok=True)
    for name,obj in [('phase44d-report.json',report),('phase44d-ledger.json',ledger)]:
        path=a.output_dir/name; tmp=path.with_suffix('.tmp'); tmp.write_text(json.dumps(obj,indent=2,allow_nan=False)+'\n'); tmp.replace(path)
    (a.output_dir/'phase44d-preview.html').write_text(render(report)); print(report['status'])
if __name__=='__main__': main()
