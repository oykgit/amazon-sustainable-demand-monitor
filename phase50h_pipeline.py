"""Offline end-to-end rehearsal; no live provider, production database or email."""
import argparse, datetime as dt, hashlib, json, sqlite3
from pathlib import Path
from contextlib import closing
from phase50f_dashboard import build, render, mount
from phase50g_notifications import Ledger, mock_send, canonical, validate
from phase44d_reporting import digest

ROOT=Path(__file__).resolve().parent
MODE='SYNTHETIC_OFFLINE_ONLY'

def previews(report):
    if report['mode']!=MODE or any(report[k] is not False for k in ('live_authorized','production_ready','purchases_enabled','commercial_reporting_enabled','render_deployed')): raise ValueError('Unsafe scope')
    if any(type(report[k]) is not int or report[k]!=0 for k in ('network_requests','database_writes','emails_sent','orders_placed','paid_calls','verified_live_opportunities')): raise ValueError('Unsafe counters')
    day=dt.date.fromisoformat(report['display_date']); assessed=dt.date.fromisoformat(report['assessment_date'])
    if day<assessed: raise ValueError('Future evidence')
    ns=[]; rows=[]; seen=set()
    def add(kind,key,payload,period=None):
        identity=dict(mode=MODE,kind=kind,key=key,period=period)
        if period is None: identity['payload']=payload
        n=dict(notification_id=digest(identity),kind=kind,key=key,period=period,subject=f'[SIMULATED / NOT SENT] {kind} — {key}',payload=payload,delivery_status='PREVIEW_ONLY')
        validate(n); ns.append(n)
    for p in report['products']:
        asin=p['asin']; key='5.0H:Amazon UK:'+asin
        if asin in seen or p['evidence_kind']!='SIMULATED' or p['purchase_authorized'] is not False: raise ValueError('Invalid product')
        seen.add(asin)
        d,h,f,s=(p[k] for k in ('discovery','history','finance','sourcing'))
        if any(x['asin']!=asin or x['title']!=p['title'] or x['evidence_kind']!='SIMULATED' for x in (d,h,f,s)): raise ValueError('Product identity mismatch')
        if d['status']!='DISCOVERY_CANDIDATE' and h['status']!='NOT_ELIGIBLE_FOR_HISTORY': raise ValueError('Discovery bypass')
        if h['status']!='SIMULATED_HISTORY_SCREEN_PASSED' and f['status']!='WITHHELD_HISTORY': raise ValueError('History bypass')
        if f['status']!='SIMULATED_FINANCIAL_SCREEN_PASSED' and s['status']!='WITHHELD_FINANCE': raise ValueError('Finance bypass')
        if s['verified_opportunity'] is not False: raise ValueError('Live claim')
        quotes={q['quote_id']:q for q in s['quotes']}
        if len(quotes)!=len(s['quotes']): raise ValueError('Duplicate quote')
        preferences=s['preferences']; expired=[]
        for qid in preferences.values():
            if qid is None: continue
            q=quotes[qid]
            if dt.date.fromisoformat(q['valid_until'])<day: expired.append(qid)
        row=dict(asin=asin,title=p['title'],discovery=d['status'],history=h['status'],finance=f['status'],sourcing=s['status'],expired_preferred_quotes=sorted(set(expired)),actionable=False,evidence_kind='SIMULATED')
        rows.append(row)
        if d['status'].startswith('EXCLUDED'): kind='REJECTION_NOTICE'
        else: kind='EVIDENCE_GAP'
        add(kind,key,row)
    if report['counts']['discovered_unique']!=len(rows): raise ValueError('Count mismatch')
    summary=dict(products=rows,verified_live_opportunities=0,actual_sales=None,actual_profit_eur=None,assessment_date=report['assessment_date'])
    add('DAILY_SUMMARY','5.0H:Amazon UK',summary,day.isoformat())
    iso=day.isocalendar(); add('WEEKLY_SUMMARY','5.0H:Amazon UK',dict(snapshot=summary,history_available=False),f'{iso.year}-W{iso.week:02d}')
    add('SYSTEM_WARNING','5.0H:commissioning',dict(status='NOT_VERIFIED',gates=sorted(report['remaining_gates'])))
    return rows,ns

def run(root,db,today):
    report=build(root,today); rows,ns=previews(report)
    if db.exists(): raise ValueError('Use a new rehearsal database')
    with closing(sqlite3.connect(db)) as c:
        l=Ledger(c); l.init(); first=[l.enqueue(n) for n in ns]
    with closing(sqlite3.connect(db)) as c:
        l=Ledger(c); repeat=[l.enqueue(n) for n in ns]; keys=[n['notification_id'] for n in ns[:3]]
        accepted=mock_send(l,keys[0],lambda p,k:'mock-'+k)
        delivered=l.reconcile_mock_delivery(keys[0],'mock-'+keys[0])
        def fail(p,k): raise TimeoutError('simulated')
        uncertain=mock_send(l,keys[1],fail); claimed=l.claim(keys[2])
    with closing(sqlite3.connect(db)) as c:
        l=Ledger(c); replay=[mock_send(l,k,lambda p,k:'mock-'+k) for k in keys]; states=l.states(); integrity=c.execute('pragma integrity_check').fetchone()[0]
    if first!=['INSERTED']*len(ns) or repeat!=['DUPLICATE']*len(ns) or accepted!='MOCK_ACCEPTED' or not delivered or uncertain!='REVIEW_REQUIRED' or not claimed or replay!=['NOT_CLAIMED']*3 or integrity!='ok': raise RuntimeError('Ledger rehearsal failed')
    def fallback(env,start): start('200 OK',[]); return [b'existing route']
    app=mount(fallback,report,enabled=True,authorize=lambda env:env.get('test.auth') is True)
    def request(path,auth,method='GET'):
        status=[]; body=b''.join(app({'PATH_INFO':path,'REQUEST_METHOD':method,'test.auth':auth},lambda s,h:status.append(s))); return status[0],body
    a,_=request('/commercial-intelligence',False); b,body=request('/commercial-intelligence/evidence.json',True); c,_=request('/commercial-intelligence',True,'POST'); d,_=request('/',False)
    if (a,b,c,d)!=('403 Forbidden','200 OK','405 Method Not Allowed','200 OK') or json.loads(body)['products']!=report['products']: raise RuntimeError('HTTP rehearsal failed')
    result=dict(phase='5.0H',status='OFFLINE_END_TO_END_READY',mode=MODE,activation_status='BLOCKED',products=rows,notification_previews=ns,notifications_enqueued=len(ns),duplicates_suppressed=len(ns),mock_deliveries=1,uncertain_outcomes=1,interrupted_claims=1,replay_claims_blocked=3,ledger_states=states,sqlite_integrity=integrity,http_rehearsal={'unauthorized':a,'authorized_json':b,'modification':c,'existing_route':d},dashboard_model_sha256=hashlib.sha256(canonical(report).encode('utf-8')).hexdigest(),dashboard_sha256=hashlib.sha256(render(report).encode('utf-8')).hexdigest(),input_sha256=report['input_sha256'],remaining_gates=sorted(set(report['remaining_gates'])|{'NEON_PRODUCTION_SCHEMA_AND_ROLES','BREVO_LIVE_DELIVERY','AUTHORIZED_PROVIDER_CONNECTIONS','LIVE_END_TO_END_VALIDATION','PRODUCTION_COMMISSIONING'}),verified_live_opportunities=0,actual_sales=None,actual_profit_eur=None,network_requests=0,production_database_writes=0,emails_sent=0,orders_placed=0,paid_calls=0,live_authorized=False,production_ready=False,purchases_enabled=False,commercial_reporting_enabled=False,render_deployed=False)
    return result,report

def export(root, output_dir, today):
    output_dir.mkdir(parents=True, exist_ok=True)
    r,d=run(root,output_dir/'phase50h-rehearsal.sqlite',today)
    html=output_dir/'phase50h-dashboard.html'
    html.write_bytes(render(d).encode('utf-8'))
    if hashlib.sha256(html.read_bytes()).hexdigest()!=r['dashboard_sha256']:
        raise RuntimeError('Dashboard HTML fingerprint mismatch')
    if hashlib.sha256(canonical(d).encode('utf-8')).hexdigest()!=r['dashboard_model_sha256']:
        raise RuntimeError('Dashboard model fingerprint mismatch')
    (output_dir/'phase50h-report.json').write_text(json.dumps(r,indent=2,allow_nan=False)+'\n',encoding='utf-8')
    return r

def main():
    p=argparse.ArgumentParser();p.add_argument('--output-dir',type=Path,required=True);a=p.parse_args()
    r=export(ROOT,a.output_dir,dt.datetime.now(dt.timezone.utc).date())
    print(r['status']);print('DASHBOARD HTML FINGERPRINT: VERIFIED');print('LIVE ACTIVATION: BLOCKED')
if __name__=='__main__': main()
