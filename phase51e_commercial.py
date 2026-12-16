"""Offline commercial comparison. No provider, database or purchasing access."""
import argparse, datetime as dt, json
from pathlib import Path
from decimal import Decimal as D, ROUND_CEILING
from phase50d_finance import dec, money
from phase50e_supplier import assess_quote
from phase51c_assessment import screen, example, UTC
from phase51d_storage import record, view

MODES=('FBA','FBM')

def annual(q, scenario):
    """Explicit assumed full-batch sales; no inferred market share or cash timing."""
    n=q['quantity']; batches=scenario['batches']; sold=scenario['sold_units']
    if type(batches) is not int or not 1<=batches<=365 or type(sold) is not int or not 0<=sold<=n*batches: raise ValueError('Invalid annual scenario')
    fx=dec(q['fx_eur_per_gbp']); price=dec(q['gross_price']); vat=dec(q['sales_vat_rate'],'1'); referral=dec(q['referral_rate_on_gross'],'1')
    costs={k:dec(v) for k,v in q['costs_ex_vat'].items()}
    # Conservative: charge all inventory and all modeled per-unit costs even if unsold.
    per_unit=sum(costs.values())+dec(q['input_vat_paid_per_unit'])-dec(q['input_vat_recoverable_per_unit'])
    setup=dec(q['setup_cost_ex_vat'])+dec(q['setup_vat_paid'])-dec(q['setup_vat_recoverable'])
    overhead=dec(scenario['annual_overhead_eur']); subscription=dec(scenario['research_subscription_eur'])
    revenue=sold*price/(1+vat)*fx
    expense=((per_unit*n*batches)+(price*referral*sold)+setup)*fx+overhead+subscription
    contribution=(price/(1+vat)-price*referral)*fx
    committed=(per_unit*n*batches+setup)*fx+overhead+subscription
    return dict(assumed_batches=batches,assumed_units_sold=sold,units_purchased=n*batches,unsold_units=n*batches-sold,net_sales_eur=money(revenue),conservative_expenses_eur=money(expense),scenario_surplus_before_income_tax_eur=money(revenue-expense),break_even_units=int((committed/contribution).to_integral_value(rounding=ROUND_CEILING)) if contribution>0 else None,actual_profit_eur=None,cash_timing_verified=False,inventory_residual_value_assumed_zero=True)

def compare(product, quotes, now, budget):
    if budget not in (500,1000): raise ValueError('Unsupported budget')
    h=screen(product,now); asin=h['asin']; out=dict(asin=asin,marketplace='UK',evidence_kind='SIMULATED',commercial_eligible=False,purchases_enabled=False,history=h,options=[],preferred_option=None,comparison_complete=False)
    if h['investigation']!='FURTHER_INVESTIGATION': return dict(out,status='WITHHELD_HISTORY')
    seen=set()
    for item in quotes:
        if item['asin']!=asin or item['fulfilment'] not in MODES: raise ValueError('Identity or fulfilment mismatch')
        q=item['quote']; key=q['quote_id']
        if key in seen: raise ValueError('Duplicate quote')
        seen.add(key)
        # Classification must be explicit, not inferred from product name.
        classification=item.get('classification')
        if classification not in ('NON_INGESTIBLE','INGESTIBLE','UNKNOWN'): raise ValueError('Invalid classification')
        if classification!='NON_INGESTIBLE':
            out['options'].append(dict(quote_id=key,status='EXCLUDED_INGESTIBLE' if classification=='INGESTIBLE' else 'PENDING_CLASSIFICATION')); continue
        r=assess_quote(q,dict(asin=asin,title='Synthetic candidate'),now.date().isoformat()); r['fulfilment']=item['fulfilment']; r['annual']=None; r['budget_eligible']=False
        if r['status']=='SIMULATED_QUOTE_ELIGIBLE':
            r['annual']=annual(q['financial_quote'],item['annual_assumptions'])
            # Include annual overhead and research in initial conservative envelope.
            a=item['annual_assumptions']; cash=dec(r['financial']['metrics']['cash_envelope_eur'])+dec(a['annual_overhead_eur'])+dec(a['research_subscription_eur'])
            r['initial_envelope_eur']=money(cash); r['budget_eligible']=cash<=D(budget)*D('.8')
        out['options'].append(r)
    eligible=[r for r in out['options'] if r.get('budget_eligible') and D(r['annual']['scenario_surplus_before_income_tax_eur'])>0]
    # Compare only equal assumed unit sales; otherwise no ranking.
    if eligible and len({r['annual']['assumed_units_sold'] for r in eligible})==1:
        eligible.sort(key=lambda r:D(r['annual']['scenario_surplus_before_income_tax_eur']),reverse=True)
        if len(eligible)==1 or eligible[0]['annual']['scenario_surplus_before_income_tax_eur']!=eligible[1]['annual']['scenario_surplus_before_income_tax_eur']: out['preferred_option']=eligible[0]['quote_id']
    return dict(out,status='SIMULATED_COMPARISON_ONLY',budget_eur=budget,reserve_eur=money(D(budget)*D('.2')))

def demo(now):
    import copy
    src=json.loads(Path('fixtures/phase50e/sourcing.json').read_text())['products']['TEST000001']
    items=[]
    for q in copy.deepcopy(src):
        q['quote_date']=now.date().isoformat(); q['valid_until']=(now.date()+dt.timedelta(days=7)).isoformat(); q['financial_quote']['quote_date']=q['quote_date']
        n=q['financial_quote']['quantity']; items.append(dict(asin='TEST000001',fulfilment='FBA',classification='NON_INGESTIBLE',quote=q,annual_assumptions=dict(batches=120//n,sold_units=120,annual_overhead_eur='60',research_subscription_eur='49')))
    fbm=copy.deepcopy(items[0]); fbm['quote']['quote_id']='SIM-A-FBM'; fbm['fulfilment']='FBM'; fbm['quote']['financial_quote']['costs_ex_vat']['fulfilment']='2.30'; items.append(fbm)
    return items

def main():
    p=argparse.ArgumentParser(); p.add_argument('--output',required=True); a=p.parse_args(); now=dt.datetime(2026,12,16,tzinfo=UTC)
    rows=[compare(example(now),demo(now),now,b) for b in (500,1000)]
    # Validate actual storage contract without a database connection.
    evidence=record('TEST000001','FINANCE','fixture:phase51e',now,now+dt.timedelta(days=7),rows[0]); assert view(evidence,now)['payload']==rows[0]
    report=dict(status='OFFLINE_COMMERCIAL_COMPARISON_READY',scenarios=rows,storage_contract_verified=True,provider_requests=0,database_writes=0,orders_placed=0,live_enabled=False,production_ready=False)
    Path(a.output).write_text(json.dumps(report,indent=2)+'\n'); print(report['status'])
if __name__=='__main__': main()
