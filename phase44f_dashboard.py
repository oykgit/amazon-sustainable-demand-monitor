"""Unified offline dashboard. Recompute all stages from common synthetic inputs."""
import argparse
import html
import json
from pathlib import Path
from phase44a_dashboard import build_dashboard
from phase44b_opportunities import build_report, FLAGS, ZERO, require
from phase44c_strategy import build_strategy
from phase44d_reporting import build_reports, digest
from phase44e_launch import build_launch

MODE='SYNTHETIC_OFFLINE_ONLY'
PATHS=('fixtures/phase44b/products.json','fixtures/phase44a/phase43h-operations-report.json','fixtures/phase44c/strategies.json','fixtures/phase44d/health.json','fixtures/phase44e/quotes.json')

def load_inputs(root=Path('.')):
    return [json.loads((root/p).read_text()) for p in PATHS]

def validate(stages):
    a,b,c,d,e=stages
    for r,phase in zip(stages,'ABCDE'):
        require(r['phase']=='4.4'+phase and r['mode']==MODE,'Invalid stage identity')
        require(all(r.get(k) is False for k in FLAGS),'Unsafe stage flags')
        require(all(type(r.get(k)) is int and r[k]==0 for k in ZERO),'Unsafe stage counters')
    require(b['foundation']==a,'Foundation mismatch')
    require(b['as_of']==c['as_of']==e['as_of']==d['summary']['evidence_as_of'],'Evidence date mismatch')
    require(d['report_date']==e['planning_date'],'Planning date mismatch')
    def index(rows):
        result={r['product_id']:r for r in rows}
        require(len(result)==len(rows),'Duplicate product')
        return result
    bi,ci,ei=map(index,(b['products'],c['products'],e['products']))
    require(bi.keys()==ci.keys()==ei.keys(),'Product coverage mismatch')
    require(sum(b['counts'].values())==len(bi) and all(n==sum(p['status']==s for p in bi.values()) for s,n in b['counts'].items()),'Count mismatch')
    require(d['summary']['counts']==b['counts'],'Reporting count mismatch')
    require(d['prepared_count']==len(d['notifications'])==e['reporting_preview_count'],'Notification count mismatch')
    require(len({n['notification_id'] for n in d['notifications']})==len(d['notifications']),'Duplicate notification')
    require(all(n['delivery_status']=='PREVIEW_ONLY' for n in d['notifications']),'Unexpected delivery state')
    require(d['emails_sent']==e['emails_sent']==e['orders_placed']==0,'Unexpected action')
    require(d['summary']['actual_sales'] is None and d['summary']['actual_profit_eur'] is None,'Invented actual performance')
    require(all(r.get('verified_live_opportunities',0)==0 for r in stages),'Live opportunity claim')
    for pid,p in bi.items():
        s,l=ci[pid],ei[pid]
        require(p['name']==s['name']==l['name'] and p['status']==s['baseline_status']==l['baseline_status'],'Product mismatch')
        require(p['purchase_authorized'] is False and s['purchase_authorized'] is False,'Purchase authorization')
        for budget in ('500','1000'):
            rec,plan=s['recommendations'][budget],l['plans'][budget]
            require(plan['purchase_authorized'] is False and plan['preferred_strategy']==rec['strategy'],'Launch strategy mismatch')
            if plan['selected']:
                require(p['status']=='SIMULATED_QUALIFIED' and rec['status']=='SIMULATED_PREFERENCE','Blocked product selected')
                require(plan['selected']['strategy']==rec['strategy'],'Selected strategy mismatch')
                require(not plan['comparison_complete'] or rec['comparison_complete'],'Comparison overstatement')
    for budget,allocation in e['allocations'].items():
        selected=allocation['selected_product_ids']; deferred=allocation['deferred_product_ids']
        require(len(set(selected+deferred))==len(selected+deferred),'Duplicate allocation')
        eligible={pid for pid,p in ei.items() if p['plans'][budget]['selected']}
        require(set(selected+deferred)==eligible,'Allocation coverage mismatch')
        total=sum(round(ei[pid]['plans'][budget]['selected']['metrics']['first_batch_cost_eur']*100) for pid in selected)
        require(total==round(allocation['allocated_eur']*100),'Allocation cost mismatch')
        require(round(allocation['reserve_eur']*100)==int(budget)*20 and total+round(allocation['unallocated_investable_eur']*100)==int(budget)*80 and total<=int(budget)*80,'Capital reserve mismatch')
    return True

def build_unified(products,operations,scenarios,health,quotes):
    a=build_dashboard(operations); b=build_report(products,operations); c=build_strategy(products,operations,scenarios); d,ledger=build_reports(products,operations,scenarios,health); e=build_launch(products,operations,scenarios,health,quotes)
    stages=[a,b,c,d,e]; validate(stages)
    replay,ledger2=build_reports(products,operations,scenarios,health,ledger)
    require(ledger==ledger2 and replay['prepared_count']==0 and replay['suppressed_count']==d['prepared_count'],'Notification replay mismatch')
    return {'phase':'4.4F','status':'OFFLINE_CONSOLIDATED_DASHBOARD_READY','mode':MODE,'marketplace':'Amazon UK','as_of':b['as_of'],'report_date':d['report_date'],'stages':dict(zip('ABCDE',stages)),'input_sha256':dict(zip(PATHS,map(digest,(products,operations,scenarios,health,quotes)))),'duplicate_replay':{'prepared':replay['prepared_count'],'suppressed':replay['suppressed_count']},'remaining_gates':sorted(set(g for r in stages for g in r['remaining_gates'])|{'SHARED_TRANSACTIONAL_NOTIFICATION_STORAGE','HOSTED_AND_LIVE_INTEGRATION','REAL_WEEKLY_HISTORY','FINAL_PURCHASE_APPROVAL'}),'verified_live_opportunities':0,'emails_sent':0,'orders_placed':0,**dict.fromkeys(FLAGS,False),**dict.fromkeys(ZERO,0)}

def render(r):
    esc=lambda x:html.escape(str(x),quote=True)
    a,b,c,d,e=(r['stages'][k] for k in 'ABCDE')
    ci={p['product_id']:p for p in c['products']}; ei={p['product_id']:p for p in e['products']}
    out=['<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Amazon Monitor 4.4F</title><style>body{font:15px system-ui;color:#172e43;background:#f1f5f8;max-width:1180px;margin:auto;padding:20px}header{background:#173449;color:white;padding:25px;border-radius:12px}section{background:white;border:1px solid #d5dfe6;padding:18px;margin:15px 0;border-radius:9px}nav{display:flex;gap:14px;flex-wrap:wrap;margin:15px 0}a{color:#185781}table{border-collapse:collapse;width:100%}td,th{padding:9px;text-align:left;vertical-align:top;border-bottom:1px solid #ddd}pre{white-space:pre-wrap;overflow-wrap:anywhere}summary{cursor:pointer;font-weight:600}.scroll{overflow:auto}.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:12px}.metric{background:#e8eff5;padding:12px;border-radius:8px}.metric strong{display:block;font-size:26px}</style><header><h1>Amazon Sustainable Demand Monitor</h1><p>Phase 4.4F · Amazon UK · SYNTHETIC OFFLINE ONLY</p><p>No live data, purchases or emails. All commercial preferences provisional.</p></header>']
    out.append('<nav>'+''.join(f'<a href="#{k}">{v}</a>' for k,v in [('summary','Overview'),('products','Products'),('capital','Capital'),('reporting','Reporting'),('health','Health and gates')])+'</nav>')
    out.append('<section id="summary"><h2>Overview</h2><p>Evidence as of '+esc(r['as_of'])+' · Report '+esc(r['report_date'])+'</p><div class="grid">')
    for name,value in [('Screened',len(b['products'])),*b['counts'].items(),('Verified live opportunities',0),('Notifications prepared',d['prepared_count'])]: out.append(f'<div class="metric"><strong>{esc(value)}</strong>{esc(name.replace("_"," ").title())}</div>')
    out.append('</div><p>Actual sales and actual profit: unavailable.</p></section><section id="products"><h2>Product decisions</h2><div class="scroll"><table><tr><th>Product</th><th>Screening</th><th>ROI %</th><th>€500 strategy</th><th>€1,000 strategy</th></tr>')
    for p in b['products']:
        s=ci[p['product_id']]; vals=[p['name'],p['status'],p['metrics'].get('roi_percent','Unavailable')]+[s['recommendations'][x]['strategy'] or s['recommendations'][x]['status'] for x in ('500','1000')]; out.append('<tr>'+''.join(f'<td>{esc(v)}</td>' for v in vals)+'</tr>')
    out.append('</table></div>')
    for p in b['products']:
        s=ci[p['product_id']]; l=ei[p['product_id']]; out.append(f'<details><summary>{esc(p["name"])} — evidence and next steps</summary><pre>{esc(json.dumps({"screening":p,"strategy":s,"launch":l},indent=2,ensure_ascii=False))}</pre></details>')
    out.append('</section><section id="capital"><h2>Capital allocation</h2><p>Independent illustrative budget scenarios; greedy ROI ordering, not optimized.</p>')
    for budget,allocation in e['allocations'].items(): out.append(f'<h3>€{esc(budget)}</h3><pre>{esc(json.dumps(allocation,indent=2))}</pre>')
    out.append('</section><section id="reporting"><h2>Reporting previews</h2><p>All previews not sent; weekly snapshot is not a historical trend. Replay suppressed '+esc(r['duplicate_replay']['suppressed'])+' duplicates.</p>')
    for n in d['notifications']: out.append(f'<details><summary>{esc(n["subject"])}</summary><pre>{esc(json.dumps(n["payload"],indent=2,ensure_ascii=False))}</pre></details>')
    out.append('</section><section id="health"><h2>Module evidence and outstanding gates</h2><p>Health information is simulated or unverified, not live monitoring.</p><pre>'+esc(json.dumps(a['modules'],indent=2))+'</pre><ul>'+''.join(f'<li>{esc(g)}</li>' for g in r['remaining_gates'])+'</ul></section></html>'); return ''.join(out)

def main():
    p=argparse.ArgumentParser(); p.add_argument('--output-dir',type=Path,required=True); a=p.parse_args(); r=build_unified(*load_inputs()); a.output_dir.mkdir(parents=True,exist_ok=True); (a.output_dir/'phase44f-report.json').write_text(json.dumps(r,indent=2,allow_nan=False)+'\n'); (a.output_dir/'phase44f-dashboard.html').write_text(render(r)); print(r['status'])
if __name__=='__main__': main()
