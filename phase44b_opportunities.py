"""Synthetic offline product screening; no provider, purchase or database integration."""
import argparse
import datetime as dt
import html
import json
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from phase44a_dashboard import build_dashboard, require

COSTS = ('landed_unit_cost','amazon_referral','fulfilment','storage','advertising','returns_allowance','other_unit_cost')
POLICY = {'minimum_monthly_units': 10, 'maximum_sellers': 20, 'minimum_roi_percent': 20, 'minimum_margin_percent': 10, 'minimum_unit_profit_eur': 2, 'reserve_percent': 20}
FLAGS = ('live_authorized','production_ready','purchases_enabled','commercial_reporting_enabled')
ZERO = ('network_requests','database_writes','paid_calls')

def number(v):
    require(type(v) in (int,float) and 0 <= v <= 10000000, 'Invalid numeric evidence')
    return Decimal(str(v))

def money(v):
    return float(v.quantize(Decimal('.01'), rounding=ROUND_HALF_UP))

def months(as_of):
    first = dt.date.fromisoformat(as_of)
    require(first.day == 1, 'As-of must be first day of month')
    index = first.year*12+first.month-1
    return [f'{n//12:04d}-{n%12+1:02d}' for n in range(index-12,index)]

def assess(p, as_of):
    require(isinstance(p,dict), 'Invalid product')
    for k in ('product_id','name'):
        require(isinstance(p.get(k),str) and bool(p[k].strip()), 'Invalid product identity')
    require(p.get('evidence_kind')=='SIMULATED' and p.get('source')=='SYNTHETIC_4_4B_FIXTURE', 'Only synthetic product evidence accepted')
    require(p.get('marketplace')=='Amazon UK', 'Unsupported marketplace')
    missing=[]; reject=[]; metrics={}
    ingestible=p.get('ingestible')
    require(ingestible is None or type(ingestible) is bool,'Invalid ingestible flag')
    if ingestible is None: missing.append('ingestible classification')
    elif ingestible: reject.append('Ingestible excluded')
    h=p.get('monthly_units')
    if h is None: missing.append('12-month demand history')
    else:
        require(isinstance(h,dict) and set(h)<=set(months(as_of)), 'Invalid history periods')
        require(all(type(v) is int and 0<=v<=10000000 for v in h.values()), 'Invalid monthly units')
        if set(h)!=set(months(as_of)): missing.append('Complete 12-month history')
        else:
            metrics['minimum_monthly_units']=min(h.values()); metrics['average_monthly_units']=money(Decimal(sum(h.values()))/12)
            if min(h.values())<POLICY['minimum_monthly_units']: reject.append('Sustained demand threshold not met')
    sellers=p.get('seller_count')
    if sellers is None: missing.append('Seller count')
    else:
        require(type(sellers) is int and 0<=sellers<=10000000,'Invalid seller count')
        metrics['seller_count']=sellers
        if sellers>POLICY['maximum_sellers']: reject.append('Seller count exceeds illustrative threshold')
    c=p.get('costs_eur')
    require(c is None or (isinstance(c,dict) and set(c)<=set(COSTS)), 'Unknown cost component')
    c=c or {}
    values={k:number(v) for k,v in c.items() if v is not None}
    missing.extend(k for k in COSTS if k not in values)
    raw={}
    for k in ('sale_price_net_vat_eur','initial_fixed_cost_eur','moq'):
        v=p.get(k)
        if v is None: missing.append(k)
        else: raw[k]=number(v)
    if 'moq' in raw: require(type(p['moq']) is int and p['moq']>0,'Invalid MOQ')
    if 'sale_price_net_vat_eur' in raw: require(raw['sale_price_net_vat_eur']>0,'Invalid sale price')
    if 'landed_unit_cost' in values: require(values['landed_unit_cost']>0,'Invalid landed cost')
    if len(values)==len(COSTS) and len(raw)==3:
        sale=raw['sale_price_net_vat_eur']; unit=sum(values.values()); qty=raw['moq']; fixed=raw['initial_fixed_cost_eur']
        # Conservative first-batch economics: allocate setup costs across the MOQ.
        cost=unit+fixed/qty; profit=sale-cost; roi=profit/cost*100; margin=profit/sale*100
        # Reserve funding for all first-batch costs, including variable selling expenses.
        capital=unit*qty+fixed
        metrics.update(unit_total_cost_eur=money(cost),unit_profit_eur=money(profit),roi_percent=money(roi),margin_percent=money(margin),first_batch_cost_eur=money(capital),moq=int(qty))
        metrics['affordable_at_500']=capital<=400; metrics['affordable_at_1000']=capital<=800
        if capital>800: reject.append('Exceeds EUR 1000 budget with 20% reserve')
        if profit<2 or roi<20 or margin<10: reject.append('Illustrative profitability threshold not met')
    state='REJECTED' if reject else ('PENDING_EVIDENCE' if missing else 'SIMULATED_QUALIFIED')
    return {'product_id':p['product_id'],'name':p['name'],'marketplace':p['marketplace'],'evidence_kind':'SIMULATED','source':p['source'],'as_of':as_of,'status':state,'missing_evidence':missing,'rejection_reasons':reject,'metrics':metrics,'rank':None,'purchase_authorized':False}

def build_report(fixture, operations):
    require(fixture.get('mode')=='SYNTHETIC_OFFLINE_ONLY','Unsupported mode')
    require(all(fixture.get(k) is False for k in FLAGS),'Unsafe flags')
    require(all(type(fixture.get(k)) is int and fixture[k]==0 for k in ZERO),'Unsafe counters')
    as_of=fixture['as_of']; months(as_of)
    foundation=build_dashboard(operations)
    require(isinstance(fixture.get('products'),list),'Invalid product list')
    rows=[assess(p,as_of) for p in fixture['products']]
    require(len({p['product_id'] for p in rows})==len(rows),'Duplicate product identity')
    qualified=sorted((p for p in rows if p['status']=='SIMULATED_QUALIFIED'),key=lambda p:(-p['metrics']['roi_percent'],-p['metrics']['minimum_monthly_units'],p['metrics']['seller_count'],p['product_id']))
    for i,p in enumerate(qualified,1): p['rank']=i
    rows=qualified+[p for p in rows if p['rank'] is None]
    return {'phase':'4.4B','status':'OFFLINE_OPPORTUNITY_DASHBOARD_READY','mode':'SYNTHETIC_OFFLINE_ONLY','as_of':as_of,'policy':POLICY.copy(),'capital_budget_eur':{'minimum':500,'maximum':1000},'counts':{s:sum(p['status']==s for p in rows) for s in ('SIMULATED_QUALIFIED','PENDING_EVIDENCE','REJECTED')},'products':rows,'verified_live_opportunities':0,'foundation':foundation,**dict.fromkeys(FLAGS,False),**dict.fromkeys(ZERO,0),'remaining_gates':['REAL_PRODUCT_ADAPTERS','VALIDATED_COMMERCIAL_THRESHOLDS','LIVE_COST_AND_VAT_VERIFICATION','RENDER_INTEGRATION','PERMANENT_SCHEDULER_VALIDATION','LIVE_DATA_AUTHORIZATION']}

def render(report):
    e=lambda v:html.escape(str(v),quote=True)
    def cell(p,k):
        v=p['metrics'].get(k); return 'Unavailable' if v is None else e(v)
    rows=''.join('<tr>'+''.join('<td>'+x+'</td>' for x in [e(p['rank'] or '—'),e(p['name']),e(p['status']),cell(p,'minimum_monthly_units'),cell(p,'seller_count'),cell(p,'unit_profit_eur'),cell(p,'roi_percent'),cell(p,'margin_percent'),cell(p,'first_batch_cost_eur'),cell(p,'affordable_at_500'),cell(p,'affordable_at_1000'),e('; '.join(p['missing_evidence']+p['rejection_reasons']) or 'Synthetic screening thresholds met')])+'</tr>' for p in report['products'])
    cards=''.join(f'<section><strong>{e(v)}</strong><span>{e(k.replace("_"," ").title())}</span></section>' for k,v in report['counts'].items())
    return f'''<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>Amazon Monitor 4.4B</title><style>body{{font:15px system-ui;color:#203449;background:#f4f7fa;margin:24px}}header{{background:#19344b;color:white;padding:22px;border-radius:12px}}main{{display:flex;flex-wrap:wrap;gap:12px;margin:20px 0}}section{{background:white;padding:18px;border:1px solid #d5dfe6;border-radius:8px;flex:1;min-width:140px}}strong{{display:block;font-size:32px}}span{{display:block}}table{{border-collapse:collapse;background:white;width:100%}}td,th{{padding:10px;text-align:left;border-bottom:1px solid #d5dfe6;vertical-align:top}}th{{background:#e3edf3}}.scroll{{overflow-x:auto}}footer{{max-width:950px}}</style></head><body><header><h1>Amazon Sustainable Demand Monitor</h1><p>Phase 4.4B | SYNTHETIC OFFLINE ONLY | Amazon UK</p><p>Zero verified live opportunities. No purchases, provider requests or commercial reporting.</p></header><main>{cards}</main><h2>Product screening — illustrative fixtures</h2><p>As of {e(report['as_of'])}. EUR scenario values; no live FX or VAT calculations.</p><div class="scroll"><table><thead><tr><th>Rank</th><th>Product</th><th>Status</th><th>Minimum monthly units</th><th>Sellers</th><th>Unit profit €</th><th>Cost ROI %</th><th>Margin %</th><th>Batch cost €</th><th>€500 budget</th><th>€1000 budget</th><th>Reasons / gaps</th></tr></thead><tbody>{rows}</tbody></table></div><footer><h2>Method and limits</h2><p>12 complete preceding calendar months; at least 10 units every month, no more than 20 sellers, at least €2 unit profit, 20% cost ROI and 10% margin. These are unvalidated example thresholds. Ranking uses ROI, minimum monthly units, seller count and product ID, not a statistically calibrated risk score. First-batch setup costs allocated over MOQ; funding reserves all first-batch costs plus 20% of budget. Sales net of VAT, costs assumed EUR and inclusive of nonrecoverable taxes; no income tax. Missing evidence stays unavailable. No purchase recommendation.</p><p>Phase 4.4A modules connected: {len(report['foundation']['modules'])} (simulated module evidence only).</p></footer></body></html>'''

def main():
    p=argparse.ArgumentParser(); p.add_argument('--input',required=True,type=Path); p.add_argument('--operations',required=True,type=Path); p.add_argument('--output-dir',required=True,type=Path); a=p.parse_args()
    r=build_report(json.loads(a.input.read_text()),json.loads(a.operations.read_text())); a.output_dir.mkdir(parents=True,exist_ok=True)
    (a.output_dir/'phase44b-report.json').write_text(json.dumps(r,indent=2,allow_nan=False)+'\n'); (a.output_dir/'phase44b-dashboard.html').write_text(render(r)); print(r['status'])
if __name__=='__main__': main()
