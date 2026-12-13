"""Offline dashboard adapter for Phase 4.3H synthetic evidence. No network or DB."""
import argparse
import html
import json
from pathlib import Path

PHASES = dict(zip(('4.3A','4.3B','4.3C','4.3D','4.3E','4.3F','4.3G'), ('Eligibility','Strategy','Suppliers','Development and compliance','Finance','Launch','Performance')))
FALSE_FLAGS = ('commercial_alerts_enabled','history_backfill_enabled','live_authorized','purchases_enabled','production_ready')
ZERO_FLAGS = ('network_requests','paid_calls','database_writes','verified_opportunities')

def require(condition, message):
    if not condition:
        raise ValueError(message)

def text_list(value):
    require(isinstance(value,list) and all(isinstance(x,str) and x.strip() for x in value),'Invalid evidence gates')
    return sorted(set(value))

def build_dashboard(report):
    require(isinstance(report,dict) and report.get('phase')=='4.3H' and report.get('mode')=='SYNTHETIC_OFFLINE_ONLY','Unsupported evidence source')
    require(all(report.get(k) is False for k in FALSE_FLAGS),'Unsafe or absent source flags')
    require(all(type(report.get(k)) is int and report[k]==0 for k in ZERO_FLAGS),'Unsafe or absent activity counters')
    summaries=report.get('fixture_summaries')
    require(isinstance(summaries,list),'Missing summaries')
    modules={}
    for row in summaries:
        require(isinstance(row,dict),'Invalid summary')
        phase=row.get('phase')
        require(isinstance(phase,str) and phase in PHASES and phase not in modules,'Unknown or duplicate phase')
        counts=row.get('counts')
        require(isinstance(counts,dict) and bool(counts) and all(isinstance(k,str) and k.strip() and type(v) is int and v>=0 for k,v in counts.items()),'Invalid fixture counts')
        modules[phase]={'phase':phase,'module':PHASES[phase],'evidence_kind':'SIMULATED','source':'Phase 4.3H fixture_summaries','collected_at':None,'fixture_counts':counts.copy(),'remaining_gates':text_list(row.get('remaining_gates'))}
    require(set(modules)==set(PHASES),'Missing phase evidence')
    return {'phase':'4.4A','status':'OFFLINE_DASHBOARD_READY','mode':'SYNTHETIC_OFFLINE_ONLY','marketplace':'Amazon UK','future_marketplaces':['Ireland','US'],'capital_budget_eur':{'minimum':500,'maximum':1000},'ingestibles_excluded':True,'strategy_options':['BRANDED_RESALE','GENERIC','PRIVATE_LABEL'],'modules':[modules[p] for p in PHASES],'commercial_metrics':{k:{'value':None,'evidence_kind':'MISSING'} for k in ('products_discovered','products_screened','verified_opportunities','historical_demand','competition','profit','roi','supplier_quotes','inventory','sales')},'verified_opportunities_in_source':0,'opportunities':[],'scheduler_status':'NOT_VERIFIED_BY_THIS_REPORT','remaining_gates':text_list(report.get('remaining_gates'))+['PRODUCT_LEVEL_ADAPTERS','EXISTING_DASHBOARD_INTEGRATION','LIVE_DATA_AUTHORIZATION'],'live_authorized':False,'production_ready':False,'purchases_enabled':False,'commercial_reporting_enabled':False,'network_requests':0,'database_writes':0,'paid_calls':0}

def render_dashboard(data):
    e=lambda v:html.escape(str(v),quote=True)
    sections=[]
    for m in data['modules']:
        counts=''.join(f'<li>{e(k)}: {e(v)}</li>' for k,v in sorted(m['fixture_counts'].items()))
        gates=''.join(f'<li>{e(g)}</li>' for g in m['remaining_gates'])
        sections.append(f'<section><h2>{e(m["phase"])} — {e(m["module"])}</h2><p>SIMULATED • Fixture counts, not product counts</p><ul>{counts}</ul><details><summary>Remaining gates</summary><ul>{gates}</ul></details></section>')
    metrics=''.join(f'<tr><th>{e(k.replace("_"," "))}</th><td>Unavailable — missing live evidence</td></tr>' for k in data['commercial_metrics'])
    gates=''.join(f'<li>{e(g)}</li>' for g in data['remaining_gates'])
    return '<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>Amazon Monitor 4.4A</title><style>body{font:16px system-ui;max-width:1100px;margin:auto;padding:24px;color:#183047;background:#f4f7fa}section{background:white;border:1px solid #d5dfe6;border-radius:10px;padding:18px}main{display:grid;grid-template-columns:repeat(auto-fit,minmax(280px,1fr));gap:14px}h2{font-size:19px}table{border-collapse:collapse;width:100%;background:white}th,td{text-align:left;padding:9px;border-bottom:1px solid #ddd}header{background:#183047;color:white;padding:24px;border-radius:10px}li{overflow-wrap:anywhere}summary{cursor:pointer}</style><header><h1>Amazon Sustainable Demand Monitor</h1><p>Phase 4.4A | OFFLINE / SIMULATED ONLY</p><p>Amazon UK • €500–€1,000 • No ingestibles</p><p>No live authorization, purchases or commercial reporting. Scheduler not verified here.</p></header><h2>Commercial metrics</h2><table>'+metrics+'</table><h2>Module evidence</h2><p>Counts are independent fixture outcomes and must not be added as unique products.</p><main>'+''.join(sections)+'</main><h2>Outstanding gates</h2><ul>'+gates+'</ul></html>'

def main():
    p=argparse.ArgumentParser(); p.add_argument('--input',required=True,type=Path); p.add_argument('--output-dir',required=True,type=Path); a=p.parse_args()
    data=build_dashboard(json.loads(a.input.read_text(encoding='utf-8')))
    a.output_dir.mkdir(parents=True,exist_ok=True)
    (a.output_dir/'phase44a-dashboard-report.json').write_text(json.dumps(data,indent=2)+'\n',encoding='utf-8')
    (a.output_dir/'phase44a-dashboard.html').write_text(render_dashboard(data),encoding='utf-8')
    print(data['status'])
if __name__=='__main__': main()
