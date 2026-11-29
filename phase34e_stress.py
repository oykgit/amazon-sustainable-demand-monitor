"""Synthetic adverse scenario replay; no live collection or purchase authorization."""
import json
from collections import Counter
from copy import deepcopy
from decimal import Decimal as D, ROUND_FLOOR
from phase34d_metrics import assess as metrics, policy_fixture, SAFETY, KEYS
from phase34c_operating import assess as operating, inputs
from phase34a_revenue import amount, pct, fmt, rounded

SAFETY={**SAFETY,'stress_calibrated':False,'stress_verified':False}
FIELDS=('price_drop','acquisition_rise','advertising_rise','fulfilment_rise','return_points','extra_months','fx_rise','volume_drop')
ZERO=dict.fromkeys(FIELDS,0)
MODERATE=dict(zip(FIELDS,(10,10,25,10,2,1,5,20)))
SEVERE=dict(zip(FIELDS,(20,20,50,20,5,3,10,40)))

def validate(shock):
    if type(shock) is not dict or set(shock)!=set(FIELDS):raise ValueError('INVALID_STRESS_SCOPE')
    for k,v in shock.items():
        if type(v) is not int or not 0<=v<= (36 if k=='extra_months' else 99 if k=='price_drop' else 100):raise ValueError('INVALID_STRESS_VALUE')

def stressed_context(ctx, shock):
    validate(shock); c=deepcopy(ctx)
    def scale(x,p):return None if x is None else fmt(amount(x)*(1+D(p)/100))
    c['sale']['gross_item']=scale(c['sale']['gross_item'],-shock['price_drop'])
    # Acquisition shock applies to stock, freight, duty, prep, other and VAT cash/credit together.
    for o in c['offers']:o['price']=scale(o['price'],shock['acquisition_rise']) if shock['acquisition_rise'] else o['price']
    for q in c['logistics']:
        if shock['acquisition_rise']:
            for k in ('price_per_saleable_pack','freight','duty','preparation','other','vat_cash','vat_recoverable'):q[k]=scale(q[k],shock['acquisition_rise'])
        if q['currency']=='GBP' and q['fx_eur_per_currency'] is not None and shock['fx_rise']:
            q['fx_eur_per_currency']=str((D(q['fx_eur_per_currency'])*(1+D(shock['fx_rise'])/100)).quantize(D('.000001')))
    for s in c['schedules']:
        for t in s['tiers']:t['charge']=scale(t['charge'],shock['fulfilment_rise'])
    for e in c['extras']:
        for k in ('inbound_batch_net','incremental_prep_net','packaging_net','handling_net','surcharge_net'):e[k]=scale(e[k],shock['fulfilment_rise'])
    for q in c['operating']:
        if q['acos_percent'] is not None:
            a=D(q['acos_percent'])*(1+D(shock['advertising_rise'])/100)
            if a>100:raise ValueError('STRESS_ACOS_OUTSIDE_MODEL')
            q['acos_percent']=fmt(a)
        if q['return_percent'] is not None:q['return_percent']=fmt(min(D(100),D(q['return_percent'])+shock['return_points']))
        if q['holding_months'] is not None:
            m=D(q['holding_months'])+shock['extra_months']
            if m>36:raise ValueError('STRESS_HOLDING_OUTSIDE_MODEL')
            q['holding_months']=fmt(m)
    return c

def assess(rows, *, policy, shocks=None, stressed_floor='3', **ctx):
    if shocks is None:shocks={'moderate':MODERATE,'severe':SEVERE,**{k:dict(ZERO,**{k:v}) for k,v in MODERATE.items()}}
    if type(shocks) is not dict or not 1<=len(shocks)<=20 or not all(type(k) is str and k for k in shocks):raise ValueError('INVALID_SCENARIOS')
    floor=amount(stressed_floor)
    if floor is None:raise ValueError('MISSING_STRESS_FLOOR')
    for shock in shocks.values():validate(shock)
    baseline=metrics(rows,policy=policy,**ctx)
    base={tuple(r[k] for k in KEYS):r for r in baseline['rows']}
    scenarios={}
    for name,shock in shocks.items():
        c=stressed_context(ctx,shock); report=operating(rows,**c); out=[]
        for r in report['rows']:
            b=base[tuple(r[k] for k in KEYS)]; flags=[]; unit=earnings=orders=margin=None
            if b['scenario_orders'] is not None:orders=b['scenario_orders']*(100-shock['volume_drop'])//100
            if r['contribution_after_operating'] is not None:
                unit=D(r['contribution_after_operating']); net=D(r['net_revenue']); margin=unit/net*100 if net>0 else None
                if unit<floor:flags.append('STRESSED_CONTRIBUTION_BELOW_FLOOR')
                if unit<=0:flags.append('STRESSED_NONPOSITIVE_CONTRIBUTION')
                if orders is not None and b['allocated_overhead'] is not None:
                    earnings=unit*orders-D(b['allocated_overhead'])
                    if earnings<=0:flags.append('STRESSED_NONPOSITIVE_EARNINGS')
            if earnings is None or r['combined_upfront_eur'] is None:flags.append('STRESS_EVIDENCE_INCOMPLETE')
            if r['combined_upfront_eur'] is not None and D(r['combined_upfront_eur'])>D(r['available_eur']):flags.append('STRESSED_BUDGET_EXCEEDED')
            hard={'STRESSED_NONPOSITIVE_CONTRIBUTION','STRESSED_NONPOSITIVE_EARNINGS','STRESSED_BUDGET_EXCEEDED'}
            decision='Rejected' if b['decision']=='Rejected' or r['decision']=='Rejected' or hard.intersection(flags) else 'Review' if b['decision']!='Synthetic metrics candidate' or r['decision']!='Synthetic operating candidate' or flags else 'Synthetic stress candidate'
            out.append(dict(**{k:r[k] for k in KEYS},baseline_decision=b['decision'],stressed_upstream_decision=r['decision'],decision=decision,reasons=sorted(set(b['reasons']+r['reasons']+flags)),baseline_contribution=b['contribution_per_order'],baseline_earnings=b['scenario_earnings_before_income_tax'],stressed_item_price=c['sale']['gross_item'],stressed_contribution=fmt(unit),stressed_margin_percent=fmt(margin),stressed_orders=orders,allocated_overhead=b['allocated_overhead'],stressed_earnings=fmt(earnings),stressed_upfront_eur=r['combined_upfront_eur'],available_eur=r['available_eur'],**SAFETY))
        scenarios[name]=dict(shock=shock,rows=out,counts=dict(Counter(r['decision'] for r in out)),**SAFETY)
    summary=[]
    for key,b in base.items():
        results=[(name,next(r for r in sc['rows'] if tuple(r[k] for k in KEYS)==key)) for name,sc in scenarios.items()]
        decisions=[r['decision'] for _,r in results]
        decision='Rejected' if 'Rejected' in decisions else 'Review' if 'Review' in decisions else 'Synthetic stress candidate'
        summary.append(dict(**{k:b[k] for k in KEYS},decision=decision,failed_scenarios=[n for n,r in results if r['decision']=='Rejected'],review_scenarios=[n for n,r in results if r['decision']=='Review'],**SAFETY))
    return dict(phase='3.4E',mode='SYNTHETIC_OFFLINE_ONLY',summary=summary,summary_counts=dict(Counter(r['decision'] for r in summary)),market=baseline['market'],engine=baseline['engine'],currency=baseline['currency'],stressed_floor=stressed_floor,baseline_counts=baseline['counts'],scenarios=scenarios,**SAFETY)

def demo():
    cases={}
    for name,market,engine,channel in [('irish_amazon','IE','RESELLING','AMAZON'),('uk_fba','UK','FBA_LAUNCH','AMAZON'),('irish_ebay','IE','RESELLING','EBAY')]:
        rows,c=inputs(market,engine,channel); cases[name]=assess(rows,policy=policy_fixture(c),**c)
    return dict(phase='3.4E',mode='SYNTHETIC_OFFLINE_ONLY',cases=cases,**SAFETY)
if __name__=='__main__':print(json.dumps(demo(),indent=2,allow_nan=False))
