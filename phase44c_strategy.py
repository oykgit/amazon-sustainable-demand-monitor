"""Offline, synthetic strategy comparison. No network or purchase capability."""
import argparse
import json
import html
from pathlib import Path
from decimal import Decimal
from phase44b_opportunities import build_report, assess, number, money, require, FLAGS, ZERO

STRATEGIES = ('BRANDED_RESALE','GENERIC','PRIVATE_LABEL')
GATES = {'BRANDED_RESALE':('authenticity','resale_permission','listing_eligibility'), 'GENERIC':('unbranded_supply','listing_eligibility','ip_clearance'), 'PRIVATE_LABEL':('manufacturer_capability','ip_clearance','differentiation','packaging_compliance')}
COMMON = ('supplier_quote','product_compliance','cost_completeness')

def compare(base, options, as_of):
    require(isinstance(options,dict) and set(options)<=set(STRATEGIES),'Unknown strategy')
    rows=[]
    for kind in STRATEGIES:
        opt=options.get(kind)
        if opt is None:
            rows.append({'strategy':kind,'status':'PENDING_EVIDENCE','reasons':['Scenario unavailable'],'metrics':{}}); continue
        require(isinstance(opt,dict) and set(opt)=={'gates','economics'},'Invalid scenario')
        gates=opt['gates']; expected=set(COMMON+GATES[kind]); require(isinstance(gates,dict) and set(gates)<=expected,'Unknown gate')
        require(all(v is None or type(v) is bool for v in gates.values()),'Invalid gate value')
        failed=[k for k in sorted(expected) if gates.get(k) is False]; missing=[k for k in sorted(expected) if gates.get(k) is None]
        econ=opt['economics']; allowed={'costs_eur','sale_price_net_vat_eur','initial_fixed_cost_eur','moq'}
        require(isinstance(econ,dict) and set(econ)<=allowed,'Invalid scenario economics')
        # Never inherit baseline costs for a different business model.
        scenario={k:v for k,v in base.items() if k not in allowed}; scenario.update(econ)
        result=assess(scenario,as_of)
        reasons=failed+result['rejection_reasons']+missing+result['missing_evidence']
        state='REJECTED' if failed or result['status']=='REJECTED' else ('PENDING_EVIDENCE' if missing or result['status']=='PENDING_EVIDENCE' else 'SIMULATED_ELIGIBLE')
        rows.append({'strategy':kind,'status':state,'reasons':reasons,'metrics':result['metrics']})
    return rows

def build_strategy(products, operations, scenarios):
    require(scenarios.get('mode')=='SYNTHETIC_OFFLINE_ONLY' and scenarios.get('as_of')==products.get('as_of'),'Invalid scenario scope')
    require(all(scenarios.get(k) is False for k in FLAGS),'Unsafe scenario flags')
    require(all(type(scenarios.get(k)) is int and scenarios[k]==0 for k in ZERO),'Unsafe scenario counters')
    foundation=build_report(products,operations)
    opts=scenarios.get('options'); require(isinstance(opts,dict),'Invalid options')
    bases={p['product_id']:p for p in products['products']}; require(set(opts)<=set(bases),'Unknown product ID')
    rows=[]
    for p in foundation['products']:
        options=compare(bases[p['product_id']],opts.get(p['product_id'],{}),foundation['as_of'])
        recommendations={}
        for budget in (500,1000):
            eligible=[x for x in options if x['status']=='SIMULATED_ELIGIBLE' and x['metrics'][f'affordable_at_{budget}']]
            # Rank by ROI then unit profit, with explicit ties requiring review.
            eligible.sort(key=lambda x:(-x['metrics']['roi_percent'],-x['metrics']['unit_profit_eur']))
            choice=None
            if p['status']=='REJECTED': state='REJECTED_BASELINE'
            elif p['status']!='SIMULATED_QUALIFIED': state='PENDING_BASELINE'
            elif not eligible: state='PENDING_EVIDENCE' if any(x['status']=='PENDING_EVIDENCE' for x in options) else 'NO_AFFORDABLE_STRATEGY'
            elif len(eligible)>1 and all(eligible[0]['metrics'][k]==eligible[1]['metrics'][k] for k in ('roi_percent','unit_profit_eur')): state='TIE_REVIEW'
            else: state='SIMULATED_PREFERENCE'; choice=eligible[0]['strategy']
            recommendations[str(budget)]={'status':state,'strategy':choice,'comparison_complete':all(x['status']!='PENDING_EVIDENCE' for x in options)}
        rows.append({'product_id':p['product_id'],'name':p['name'],'baseline_status':p['status'],'scenarios':options,'recommendations':recommendations,'purchase_authorized':False})
    return {'phase':'4.4C','status':'OFFLINE_STRATEGY_DASHBOARD_READY','mode':'SYNTHETIC_OFFLINE_ONLY','as_of':foundation['as_of'],'products':rows,'verified_live_opportunities':0,**dict.fromkeys(FLAGS,False),**dict.fromkeys(ZERO,0),'remaining_gates':['LIVE_STRATEGY_EVIDENCE','CALIBRATED_THRESHOLDS','VAT_FX_VALIDATION','RENDER_INTEGRATION','PERMANENT_SCHEDULER_VALIDATION']}

def render(report):
    e=lambda x:html.escape(str(x),quote=True)
    out=['<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>Phase 4.4C</title><style>body{font:15px system-ui;background:#f4f7fa;color:#203449;margin:24px}header{background:#19344b;color:white;padding:22px;border-radius:12px}section{background:white;padding:18px;margin:16px 0;border-radius:8px}table{border-collapse:collapse;width:100%}td,th{padding:9px;border-bottom:1px solid #ddd;text-align:left;vertical-align:top}.scroll{overflow:auto}</style><header><h1>Amazon Monitor | 4.4C</h1><p>SYNTHETIC OFFLINE ONLY · Amazon UK · no purchases or live recommendations</p></header>']
    for p in report['products']:
        out.append(f'<section><h2>{e(p["name"])}</h2><p>Baseline: {e(p["baseline_status"])}</p>')
        for b,r in p['recommendations'].items(): out.append(f'<p>€{e(b)}: {e(r["strategy"] or r["status"])}; comparison complete: {e(r["comparison_complete"])}</p>')
        out.append('<div class="scroll"><table><tr><th>Model</th><th>Status</th><th>Profit €</th><th>ROI %</th><th>Batch cost €</th><th>Evidence gaps / reasons</th></tr>')
        for s in p['scenarios']:
            vals=[s['strategy'],s['status']]+[s['metrics'].get(k,'Unavailable') for k in ('unit_profit_eur','roi_percent','first_batch_cost_eur')]+['; '.join(s['reasons']) or 'Synthetic gates met']
            out.append('<tr>'+''.join(f'<td>{e(v)}</td>' for v in vals)+'</tr>')
        out.append('</table></div></section>')
    out.append('<footer>Illustrative thresholds inherited from 4.4B; preferences rank eligible models by ROI then profit. Missing options may change the result. Baseline rejection is conservative. No live VAT, FX, regulatory or supplier verification.</footer></html>'); return ''.join(out)

def main():
    p=argparse.ArgumentParser(); p.add_argument('--products',type=Path,required=True); p.add_argument('--operations',type=Path,required=True); p.add_argument('--scenarios',type=Path,required=True); p.add_argument('--output-dir',type=Path,required=True); a=p.parse_args()
    r=build_strategy(*(json.loads(x.read_text()) for x in (a.products,a.operations,a.scenarios))); a.output_dir.mkdir(parents=True,exist_ok=True); (a.output_dir/'phase44c-report.json').write_text(json.dumps(r,indent=2,allow_nan=False)+'\n'); (a.output_dir/'phase44c-dashboard.html').write_text(render(r)); print(r['status'])
if __name__=='__main__': main()
