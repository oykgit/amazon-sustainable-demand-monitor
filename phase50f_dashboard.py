"""Read-only staging dashboard. No provider, database or delivery integrations."""
import argparse
import datetime as dt
import hashlib
import html
import json
from pathlib import Path
from phase44f_dashboard import build_unified, load_inputs
from phase50b_discovery import run
from phase50c_history import build as history_build
from phase50d_finance import build as finance_build
from phase50e_supplier import build as sourcing_build

ROOT = Path(__file__).resolve().parent
PREFIX = '/commercial-intelligence'
PATHS = ('fixtures/phase50b/feed.json', 'fixtures/phase50c/history.json', 'fixtures/phase50d/finance.json', 'fixtures/phase50e/sourcing.json')
FLAGS = ('production_ready','purchases_enabled','commercial_reporting_enabled')
COUNTERS = ('database_writes','emails_sent','orders_placed','verified_live_opportunities')

def validate(stages):
    expected = ('OFFLINE_DISCOVERY_READY','OFFLINE_HISTORY_READY','OFFLINE_FINANCE_READY','OFFLINE_SOURCING_READY')
    indexes=[]
    for i, (stage, status) in enumerate(zip(stages, expected)):
        if stage.get('status') != status or stage.get('phase') != '5.0'+'BCDE'[i]: raise ValueError('Stage status mismatch')
        if stage.get('mode') != ('offline' if i==0 else 'SYNTHETIC_OFFLINE_ONLY'): raise ValueError('Non-synthetic source')
        if any(stage.get(k) is not False for k in FLAGS): raise ValueError('Unsafe flags')
        if any(type(stage.get(k)) is not int or stage[k] != 0 for k in COUNTERS): raise ValueError('Unsafe counters')
        if i and (stage.get('live_authorized') is not False or stage.get('marketplace') != 'Amazon UK' or stage.get('network_requests') != 0 or stage.get('paid_calls') != 0): raise ValueError('Unsafe stage')
        if not i and (stage.get('network_attempts') != 0 or stage.get('paid_calls_authorized') != 0 or stage.get('scheduler_commissioned') is not False): raise ValueError('Unsafe discovery')
        rows=stage['products']; idx={p['asin']:p for p in rows}
        if len(idx)!=len(rows) or any(p.get('evidence_kind')!='SIMULATED' for p in rows): raise ValueError('Invalid product evidence')
        indexes.append(idx)
    if len(stages)!=4 or not all(x.keys()==indexes[0].keys() for x in indexes): raise ValueError('Product coverage mismatch')
    if not stages[1]['as_of']==stages[2]['as_of']==stages[3]['as_of']: raise ValueError('Assessment date mismatch')
    if stages[1]['discovery_sha256'] != stages[0]['source_sha256']: raise ValueError('Discovery fingerprint mismatch')
    for asin, d in indexes[0].items():
        h,f,s=[x[asin] for x in indexes[1:]]
        if not d['title']==h['title']==f['title']==s['title']: raise ValueError('Product title mismatch')
        if d['status']!='DISCOVERY_CANDIDATE' and h['status']!='NOT_ELIGIBLE_FOR_HISTORY': raise ValueError('Discovery exclusion bypass')
        if h['status']!='SIMULATED_HISTORY_SCREEN_PASSED' and f['status']!='WITHHELD_HISTORY': raise ValueError('History exclusion bypass')
        if s['finance_status']!=f['status'] or (f['status']!='SIMULATED_FINANCIAL_SCREEN_PASSED' and s['status']!='WITHHELD_FINANCE'): raise ValueError('Finance exclusion bypass')
        if s.get('verified_opportunity') is not False: raise ValueError('Verified opportunity claim')
    return indexes

def build(root=ROOT, today=None):
    today=today or dt.datetime.now(dt.timezone.utc).date()
    feed=root/PATHS[0]; h,f,s=[json.loads((root/p).read_bytes()) for p in PATHS[1:]]
    stages=[run('offline',feed,{}),history_build(feed,h),finance_build(feed,h,f),sourcing_build(feed,h,f,s)]
    indexes=validate(stages)
    legacy=build_unified(*load_inputs(root))
    as_of=dt.date.fromisoformat(stages[3]['as_of'])
    products=[]
    for asin,d in indexes[0].items():
        hist,fin,src=[x[asin] for x in indexes[1:]]
        quotes=[]
        for q in src['quotes']:
            quotes.append(dict(q, current_date_validity='EXPIRED' if q.get('valid_until') and dt.date.fromisoformat(q['valid_until'])<today else 'NOT_VERIFIED'))
        products.append(dict(asin=asin,title=d['title'],evidence_kind='SIMULATED',discovery=d,history=hist,finance=fin,sourcing=dict(src,quotes=quotes),purchase_authorized=False))
    return dict(phase='5.0F',status='OFFLINE_WEB_DASHBOARD_READY',mode='SYNTHETIC_OFFLINE_ONLY',marketplace='Amazon UK',assessment_date=as_of.isoformat(),display_date=today.isoformat(),snapshot_age_days=(today-as_of).days,products=products,counts={'discovered_unique':len(products),'history_passed':sum(p['history']['status']=='SIMULATED_HISTORY_SCREEN_PASSED' for p in products),'finance_passed':sum(p['finance']['status']=='SIMULATED_FINANCIAL_SCREEN_PASSED' for p in products)},verified_live_opportunities=0,actual_sales=None,actual_profit_eur=None,live_data_status='UNAVAILABLE',scheduler_status='NOT_VERIFIED',render_deployed=False,live_authorized=False,production_ready=False,purchases_enabled=False,commercial_reporting_enabled=False,network_requests=0,database_writes=0,emails_sent=0,orders_placed=0,paid_calls=0,input_sha256={p:hashlib.sha256((root/p).read_bytes()).hexdigest() for p in PATHS},remaining_gates=sorted(set(g for r in stages[1:] for g in r['remaining_gates'])|{'RENDER_ENTRYPOINT_REVIEW','EXISTING_AUTHENTICATION_INTEGRATION','HOSTED_HTTP_SMOKE_TEST','LIVE_READ_MODEL','SHARED_NOTIFICATION_STORAGE'}),legacy_demo=legacy)

def render(report):
    e=lambda v:html.escape(str(v),quote=True)
    out=['<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>Amazon Monitor | 5.0F</title><style>body{font:15px system-ui;background:#f0f4f8;color:#183047;max-width:1120px;margin:auto;padding:20px}header{background:#173449;color:white;padding:25px;border-radius:12px}section{background:white;border:1px solid #d6e0e7;padding:18px;margin:15px 0;border-radius:10px}nav{display:flex;gap:14px;flex-wrap:wrap;margin:15px 0}a{color:#185781}table{border-collapse:collapse;width:100%}td,th{text-align:left;padding:10px;border-bottom:1px solid #ddd;vertical-align:top}pre{white-space:pre-wrap;overflow-wrap:anywhere}summary{cursor:pointer;font-weight:600}.scroll{overflow:auto}.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:12px}.metric{background:#e8eff5;padding:12px;border-radius:8px}.metric strong{display:block;font-size:26px}</style><header><h1>Amazon Sustainable Demand Monitor</h1><p>Phase 5.0F · Amazon UK · READ-ONLY SIMULATION</p><p>No genuine market data, purchases or emails. Render deployment not verified.</p></header><nav><a href="#overview">Overview</a><a href="#products">Products</a><a href="#reports">Reporting</a><a href="#health">Health and gates</a></nav>']
    out.append('<section id="overview"><h2>Commercial evidence overview</h2><p>Fixture assessment date: '+e(report['assessment_date'])+' · Display date: '+e(report['display_date'])+'</p><div class="grid">')
    for k,v in [*report['counts'].items(),('verified_live_opportunities',0)]:out.append(f'<div class="metric"><strong>{e(v)}</strong>{e(k.replace("_"," ").title())}</div>')
    out.append('</div><p>Actual sales, profit and live provider health: unavailable. All historical assessments are simulated; no purchase authorization.</p></section><section id="products"><h2>Product evidence</h2><div class="scroll"><table><tr><th>Product</th><th>Discovery</th><th>History</th><th>Finance</th><th>Sourcing</th></tr>')
    for p in report['products']:
        out.append('<tr>'+''.join(f'<td>{e(v)}</td>' for v in [p['title'],*[p[k]['status'] for k in ('discovery','history','finance','sourcing')]])+'</tr>')
    out.append('</table></div>')
    for p in report['products']:
        out.append(f'<details><summary>{e(p["title"])} — full evidence, strategy and capital scenarios</summary><p>All supplier quotes are simulated. Current-date validity is separately labelled; expired quotations are not actionable.</p><pre>{e(json.dumps(p,indent=2,ensure_ascii=False))}</pre></details>')
    legacy=report['legacy_demo']; reporting=legacy['stages']['D']
    out.append(' </section><section id="reports"><h2>Reporting rehearsal (separate Phase 4.4 fixture cohort)</h2><p>Do not combine these counts with the Phase 5.0 product cohort. No notifications sent. Weekly report is a snapshot, not historical analysis.</p>')
    for n in reporting['notifications']:out.append(f'<details><summary>{e(n["subject"])}</summary><pre>{e(json.dumps(n["payload"],indent=2,ensure_ascii=False))}</pre></details>')
    out.append('</section><section id="health"><h2>Operational status and outstanding gates</h2><p>Scheduler not verified; live providers unavailable; production activation blocked.</p><ul>'+''.join(f'<li>{e(g)}</li>' for g in report['remaining_gates'])+'</ul></section></html>')
    return ''.join(out)

def mount(existing_app, report, *, enabled=False, authorize=None):
    """Explicit mount; caller must supply existing authenticated-session predicate.
    No automatic mount or standalone public server. Existing routes pass through unchanged.
    """
    if enabled and not callable(authorize): raise ValueError('Existing authentication required')
    page=render(report).encode('utf-8')
    payload=(json.dumps({k:v for k,v in report.items() if k!='legacy_demo'},ensure_ascii=False,allow_nan=False)+'\n').encode('utf-8')
    def app(env,start):
        path=env.get('PATH_INFO','')
        if not enabled or path not in (PREFIX,PREFIX+'/',PREFIX+'/evidence.json'): return existing_app(env,start)
        status='200 OK'; typ='text/html; charset=utf-8'; body=page; extra=[]
        try: allowed=authorize(env) is True
        except Exception: allowed=False
        if not allowed: status='403 Forbidden'; body=b'Forbidden'; typ='text/plain; charset=utf-8'
        elif env.get('REQUEST_METHOD') not in ('GET','HEAD'): status='405 Method Not Allowed'; body=b'Method not allowed'; typ='text/plain; charset=utf-8'; extra=[('Allow','GET, HEAD')]
        elif path.endswith('.json'): body=payload; typ='application/json; charset=utf-8'
        start(status,[('Content-Type',typ),('Content-Length',str(len(body))),('Cache-Control','no-store'),('X-Content-Type-Options','nosniff'),('X-Frame-Options','DENY'),('Referrer-Policy','no-referrer'),('Content-Security-Policy',"default-src 'none'; style-src 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")]+extra)
        return [] if env.get('REQUEST_METHOD')=='HEAD' else [body]
    return app

def main():
    p=argparse.ArgumentParser();p.add_argument('--output-dir',type=Path,required=True);a=p.parse_args();r=build();a.output_dir.mkdir(parents=True,exist_ok=True);(a.output_dir/'phase50f-dashboard.json').write_text(json.dumps(r,indent=2,allow_nan=False)+'\n');(a.output_dir/'phase50f-dashboard.html').write_text(render(r));print(r['status']);print('RENDER DEPLOYMENT: NOT VERIFIED')
if __name__=='__main__':main()
