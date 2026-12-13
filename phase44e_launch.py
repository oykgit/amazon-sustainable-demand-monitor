"""Offline supplier and launch planning. Synthetic quotes only; no external actions."""
import argparse
import datetime as dt
from decimal import Decimal
import html
import json
from pathlib import Path
from phase44b_opportunities import assess, number, FLAGS, ZERO, require
from phase44c_strategy import build_strategy
from phase44d_reporting import build_reports

MODE='SYNTHETIC_OFFLINE_ONLY'
GATES=('identity_checked','quote_checked','quality_history','product_compliance','ip_clearance','packaging_checked','sample_inspected')
EXTRA={'GENERIC':('unbranded_supply',),'PRIVATE_LABEL':('manufacturer_capability','branding_rights'),'BRANDED_RESALE':('authenticity','resale_permission')}
ROUTES=('FBA','FBM')
ECON={'costs_eur','sale_price_net_vat_eur','initial_fixed_cost_eur','moq'}

def evaluate_quote(base, quote, as_of, planning_date):
    require(isinstance(quote,dict) and set(quote)=={'quote_id','supplier','strategy','evidence_kind','quote_date','valid_until','lead_days','gates','routes'},'Invalid quote schema')
    for k in ('quote_id','supplier'):
        require(isinstance(quote[k],str) and bool(quote[k].strip()),'Invalid quote identity')
    kind=quote['strategy']; require(kind in EXTRA and quote['evidence_kind']=='SIMULATED','Invalid quote scope')
    issued=dt.date.fromisoformat(quote['quote_date']); expiry=dt.date.fromisoformat(quote['valid_until'])
    require(issued<=expiry and issued<=planning_date,'Invalid quote dates')
    gates=quote['gates']; expected=set(GATES+EXTRA[kind]); require(isinstance(gates,dict) and set(gates)<=expected,'Unknown supplier gate')
    require(all(v is None or type(v) is bool for v in gates.values()),'Invalid gate')
    missing=[k for k in sorted(expected) if gates.get(k) is None]; failed=[k for k in sorted(expected) if gates.get(k) is False]
    if expiry<planning_date: missing.append('Current supplier quotation')
    lead=quote['lead_days']; require(lead is None or (type(lead) is int and 1<=lead<=3650),'Invalid lead time')
    if lead is None: missing.append('Lead time')
    routes=quote['routes']; require(isinstance(routes,dict) and set(routes)<=set(ROUTES),'Unknown fulfilment route')
    rows=[]
    for route in ROUTES:
        opt=routes.get(route)
        if opt is None:
            rows.append({'route':route,'status':'REJECTED' if failed else 'PENDING_EVIDENCE','reasons':failed+missing+['Route quotation unavailable'],'metrics':{}}); continue
        require(isinstance(opt,dict) and set(opt)=={'economics','sample_cost_eur','route_feasible'},'Invalid route schema')
        econ=opt['economics']; require(isinstance(econ,dict) and set(econ)<=ECON,'Invalid economics')
        sample=opt['sample_cost_eur']; feasible=opt['route_feasible']; require(feasible is None or type(feasible) is bool,'Invalid route gate')
        gaps=missing.copy(); rejects=failed.copy()
        if feasible is None: gaps.append('Fulfilment feasibility')
        elif not feasible: rejects.append('Fulfilment infeasible')
        if sample is None: gaps.append('Sample cost')
        else: require(number(sample)==number(sample).quantize(Decimal('.01')),'Sub-cent sample cost')
        for v in [econ.get('initial_fixed_cost_eur'), *(econ.get('costs_eur') or {}).values()]:
            if v is not None: require(number(v)==number(v).quantize(Decimal('.01')),'Sub-cent cost')
        scenario={k:v for k,v in base.items() if k not in ECON}; scenario.update(econ)
        # Fixed costs supplied here exclude samples. Include sample cost exactly once.
        if sample is None or econ.get('initial_fixed_cost_eur') is None: scenario['initial_fixed_cost_eur']=None
        else: scenario['initial_fixed_cost_eur']=float(number(econ['initial_fixed_cost_eur'])+number(sample))
        result=assess(scenario,as_of); gaps+=result['missing_evidence']; rejects+=result['rejection_reasons']
        status='REJECTED' if rejects else ('PENDING_EVIDENCE' if gaps else 'SIMULATED_ELIGIBLE')
        rows.append({'route':route,'status':status,'reasons':rejects+gaps,'metrics':result['metrics'],'sample_cost_eur':sample})
    return {'quote_id':quote['quote_id'],'supplier':quote['supplier'],'strategy':kind,'lead_days':lead,'quote_date':quote['quote_date'],'valid_until':quote['valid_until'],'routes':rows}

def build_launch(products,operations,scenarios,health,quotes):
    require(quotes.get('mode')==MODE and quotes.get('as_of')==products.get('as_of'),'Invalid quote scope')
    require(all(quotes.get(k) is False for k in FLAGS),'Unsafe quote flags')
    require(all(type(quotes.get(k)) is int and quotes[k]==0 for k in ZERO),'Unsafe quote counters')
    planning_date=dt.date.fromisoformat(quotes['planning_date']); require(planning_date>=dt.date.fromisoformat(products['as_of']),'Planning date predates evidence')
    require(quotes['planning_date']==health.get('report_date'),'Planning/report date mismatch')
    c=build_strategy(products,operations,scenarios); d,_=build_reports(products,operations,scenarios,health)
    bases={p['product_id']:p for p in products['products']}; q=quotes.get('quotes'); require(isinstance(q,dict) and set(q)<=set(bases),'Unknown product ID')
    rows=[]; ids=set()
    for p in c['products']:
        entries=q.get(p['product_id'],[]); require(isinstance(entries,list),'Invalid supplier list')
        suppliers=[evaluate_quote(bases[p['product_id']],x,c['as_of'],planning_date) for x in entries]
        for s in suppliers:
            require(s['quote_id'] not in ids,'Duplicate quote identity'); ids.add(s['quote_id'])
        plans={}
        for budget in (500,1000):
            rec=p['recommendations'][str(budget)]; choice=rec['strategy']; eligible=[]
            for s in suppliers:
                if s['strategy']!=choice: continue
                for r in s['routes']:
                    if r['status']=='SIMULATED_ELIGIBLE' and r['metrics'][f'affordable_at_{budget}']:
                        eligible.append({'quote_id':s['quote_id'],'supplier':s['supplier'],'route':r['route'],'strategy':choice,'lead_days':s['lead_days'],'metrics':r['metrics']})
            eligible.sort(key=lambda x:(-x['metrics']['roi_percent'],-x['metrics']['unit_profit_eur'],x['lead_days'],x['quote_id'],x['route']))
            selected=None
            if rec['status']!='SIMULATED_PREFERENCE': state='BLOCKED_BY_STRATEGY'
            elif not eligible: state='NO_ELIGIBLE_QUOTE'
            elif len(eligible)>1 and all(eligible[0]['metrics'][k]==eligible[1]['metrics'][k] for k in ('roi_percent','unit_profit_eur')) and eligible[0]['lead_days']==eligible[1]['lead_days']: state='TIE_REVIEW'
            else: state='SIMULATED_LAUNCH_PLAN'; selected=eligible[0]
            relevant=[r for s in suppliers if s['strategy']==choice for r in s['routes']]
            steps=['Obtain genuine dated supplier quotations and verify identity and payment terms','Confirm product-specific compliance and intellectual property rights','Request and physically inspect samples; approve product specification','Confirm packaging, labelling and branding requirements','Recalculate landed cost, VAT, FX, Amazon fees and returns using current evidence','Confirm FBA or FBM logistics, listing eligibility and inventory capacity','Review final capital allocation and obtain explicit purchase approval'] if selected else ['Resolve strategy or supplier evidence gaps before launch planning']
            if selected and choice=='PRIVATE_LABEL': steps.insert(3,'Approve differentiation, manufacturer capability and own-brand packaging')
            plans[str(budget)]={'status':state,'preferred_strategy':choice,'selected':selected,'eligible_routes':len(eligible),'comparison_complete':bool(relevant) and rec['comparison_complete'] and all(r['status']!='PENDING_EVIDENCE' for r in relevant),'next_steps':steps,'purchase_authorized':False}
        rows.append({'product_id':p['product_id'],'name':p['name'],'baseline_status':p['baseline_status'],'suppliers':suppliers,'plans':plans})
    # Illustrative greedy allocation, never a purchasing decision. One batch per product.
    allocations={}
    for budget in (500,1000):
        available=budget*80; selected=[]; deferred=[] # cents
        candidates=[(p['product_id'],p['plans'][str(budget)]['selected']) for p in rows if p['plans'][str(budget)]['selected']]
        candidates.sort(key=lambda x:(-x[1]['metrics']['roi_percent'],x[0]))
        for pid,s in candidates:
            # Round funding upward to cents; source metrics already rounded to cents.
            cost=int(round(s['metrics']['first_batch_cost_eur']*100))
            if cost<=available: selected.append(pid); available-=cost
            else: deferred.append(pid)
        allocations[str(budget)]={'selected_product_ids':selected,'deferred_product_ids':deferred,'allocated_eur':(budget*80-available)/100,'unallocated_investable_eur':available/100,'reserve_eur':budget*.2,'method':'Illustrative greedy ROI order; not optimized or authorized'}
    return {'phase':'4.4E','status':'OFFLINE_LAUNCH_DASHBOARD_READY','mode':MODE,'as_of':c['as_of'],'planning_date':quotes['planning_date'],'marketplace':'Amazon UK','products':rows,'allocations':allocations,'reporting_preview_count':d['prepared_count'],'verified_live_opportunities':0,'orders_placed':0,'emails_sent':0,**dict.fromkeys(FLAGS,False),**dict.fromkeys(ZERO,0),'remaining_gates':['REAL_SUPPLIER_EVIDENCE','PHYSICAL_SAMPLE_INSPECTION','REGULATORY_VERIFICATION','LIVE_VAT_FX_FEES','FINAL_PURCHASE_APPROVAL','RENDER_INTEGRATION','PERMANENT_SCHEDULER_VALIDATION']}

def render(report):
    e=lambda v:html.escape(str(v),quote=True)
    out=['<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>4.4E Launch planning</title><style>body{font:15px system-ui;background:#f4f7fa;color:#203449;margin:24px}header{background:#19344b;color:white;padding:22px;border-radius:12px}section{background:white;padding:18px;margin:16px 0;border-radius:8px}table{border-collapse:collapse;width:100%}td,th{padding:9px;border-bottom:1px solid #ddd;text-align:left;vertical-align:top}.scroll{overflow:auto}</style><header><h1>Amazon Monitor | 4.4E</h1><p>SYNTHETIC OFFLINE ONLY · Amazon UK · no actual suppliers or orders</p></header>']
    for p in report['products']:
        out.append(f'<section><h2>{e(p["name"])}</h2><div class="scroll"><table><tr><th>Supplier</th><th>Route</th><th>Status</th><th>Batch €</th><th>ROI %</th><th>Evidence gaps</th></tr>')
        for s in p['suppliers']:
            for r in s['routes']:
                vals=[s['supplier'],r['route'],r['status'],r['metrics'].get('first_batch_cost_eur','Unavailable'),r['metrics'].get('roi_percent','Unavailable'),'; '.join(r['reasons']) or 'Synthetic gates met']
                out.append('<tr>'+''.join(f'<td>{e(v)}</td>' for v in vals)+'</tr>')
        out.append('</table></div>')
        for b,plan in p['plans'].items():
            s=plan['selected']; out.append(f'<h3>€{e(b)}: {e(plan["status"])}</h3><p>{e(s["supplier"]+" / "+s["route"] if s else "No selected quote")} · comparison complete: {e(plan["comparison_complete"])}</p><ol>'+''.join(f'<li>{e(v)}</li>' for v in plan['next_steps'])+'</ol>')
        out.append('</section>')
    out.append('<section><h2>Illustrative capital allocation</h2>')
    for b,a in report['allocations'].items(): out.append(f'<p>€{e(b)}: allocated €{e(a["allocated_eur"])}; reserve €{e(a["reserve_eur"])}; unallocated €{e(a["unallocated_investable_eur"])}; deferred {e(a["deferred_product_ids"])}</p>')
    out.append('</section><footer>All quotes and gates are fictional. Route estimates include sample cost once. No actual supplier verification, orders or email delivery. Greedy allocation is illustrative, not optimal.</footer></html>'); return ''.join(out)

def main():
    p=argparse.ArgumentParser()
    for k in ('products','operations','scenarios','health','quotes','output-dir'): p.add_argument('--'+k,type=Path,required=True)
    a=p.parse_args(); r=build_launch(*(json.loads(x.read_text()) for x in (a.products,a.operations,a.scenarios,a.health,a.quotes))); a.output_dir.mkdir(parents=True,exist_ok=True); (a.output_dir/'phase44e-report.json').write_text(json.dumps(r,indent=2,allow_nan=False)+'\n'); (a.output_dir/'phase44e-dashboard.html').write_text(render(r)); print(r['status'])
if __name__=='__main__': main()
