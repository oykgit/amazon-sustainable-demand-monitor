"""Offline, one-batch cash simulation. No live data, orders, or reinvestment."""
import json
from collections import Counter
from decimal import Decimal as D, ROUND_CEILING
from phase34e_stress import assess as stress, SAFETY, KEYS
from phase34d_metrics import policy_fixture
from phase34c_operating import assess as operating, inputs
from phase34b_fulfilment import assess as fulfilment, ceil
from phase34a_revenue import assess as revenue, amount, rounded, fmt
from phase33f_logistics import fx

SAFETY={**SAFETY,'cash_flow_verified':False,'turnover_verified':False,'payout_verified':False}
FIELDS={'scope','market','currency','marketplace','engine','daily_orders','payout_days','horizon_days','operating_cash_buffer_percent','minimum_sell_through_percent','maximum_recovery_days'}
def policy_for(ctx):
    s=ctx['sale']
    return dict(scope='SYNTHETIC_CAPITAL_POLICY',market=s['market'],currency=s['currency'],marketplace=s['marketplace'],engine=ctx['engine'],daily_orders=3,payout_days=14,horizon_days=90,operating_cash_buffer_percent=20,minimum_sell_through_percent=80,maximum_recovery_days=60)

def validate(p,ctx):
    if type(p) is not dict or set(p)!=FIELDS or any(p[k]!=v for k,v in policy_for(ctx).items() if k in ('scope','market','currency','marketplace','engine')):raise ValueError('CAPITAL_POLICY_SCOPE_MISMATCH')
    for k,lo,hi in [('daily_orders',0,10000),('payout_days',0,180),('horizon_days',1,365),('operating_cash_buffer_percent',0,100),('minimum_sell_through_percent',0,100),('maximum_recovery_days',1,365)]:
        if p[k] is not None and (type(p[k]) is not int or not lo<=p[k]<=hi):raise ValueError('INVALID_CAPITAL_POLICY:'+k)

def simulate(*,quantity,lead,daily,payout,horizon,available,upfront,overhead,storage,dispatch,settlement,order_cap=None):
    """All monetary inputs EUR; pay costs before same-day settlement. No credit/reinvestment.
    Negative balances are counterfactual funding needs, never authorized borrowing."""
    if any(type(x) is not int or x<0 for x in (quantity,lead,daily,payout,horizon)) or not quantity or not 1<=horizon<=365:raise ValueError('INVALID_SIMULATION_QUANTITY')
    if any(not isinstance(x,D) or not x.is_finite() or x<0 for x in (available,upfront,overhead,storage,dispatch,settlement)):raise ValueError('INVALID_SIMULATION_CASH')
    if order_cap is None:order_cap=quantity
    if type(order_cap) is not int or not 0<=order_cap<=quantity:raise ValueError('INVALID_ORDER_CAP')
    cash=available-upfront-overhead-storage; low=cash; stock=quantity; pending={}; ledger=[]; sold=0; last_sale=None; last_deficit=0 if cash<available else None; first_recovery=0 if cash>=available else None
    for day in range(1,horizon+1):
        n=min(stock,daily,order_cap-sold) if day>lead else 0; stock-=n; sold+=n
        if n:
            last_sale=day; pending[day+payout]=pending.get(day+payout,D(0))+settlement*n
        cash-=dispatch*n; low=min(low,cash)
        received=pending.pop(day,D(0)); cash+=received
        if cash<available:last_deficit=day
        elif first_recovery is None:first_recovery=day
        ledger.append(dict(day=day,orders=n,stock=stock,dispatch_cash=fmt(dispatch*n),settled_cash=fmt(received),closing_cash=fmt(cash)))
    recovery=None if cash<available else (0 if last_deficit is None else last_deficit+1)
    settled=not pending; complete=stock==0 and settled and recovery is not None and low>=0
    cycle=max(last_sale+payout,recovery) if complete and last_sale is not None else None
    # Average on-hand inventory includes the opening batch at receipt and closing balances on selling days.
    onhand=[D(x['stock']) for x in ledger if x['day']>lead]
    avg=(sum(onhand,D(0))+quantity)/(len(onhand)+1) if onhand else None
    turns=D(sold)/avg if avg else None
    return dict(sold_orders=sold,remaining_inventory=stock,sell_through_percent=fmt(D(sold)*100/quantity),average_onhand_packs=fmt(avg),period_inventory_turns=fmt(turns),last_dispatch_day=last_sale,first_cash_recovery_day=first_recovery,sustained_cash_recovery_day=recovery,complete_cycle_days=cycle,completed_cycle=complete,hypothetical_repeat_cycles=horizon//cycle if cycle else 0,peak_funding_gap_eur=fmt(max(D(0),-low)),peak_cash_committed_eur=fmt(available-low),closing_cash_eur=fmt(cash),unsettled_receipts_eur=fmt(sum(pending.values(),D(0))),cash_surplus_eur=fmt(cash-available),ledger=ledger)

def assess(rows,*,policy,capital_policy,**ctx):
    validate(capital_policy,ctx); p=capital_policy
    sr=stress(rows,policy=policy,**ctx); op=operating(rows,**ctx)
    fc=fulfilment(rows,**{k:v for k,v in ctx.items() if k!='operating'})
    rev=revenue(rows,**{k:v for k,v in ctx.items() if k not in ('operating','schedules','extras')})
    index=lambda xs:{tuple(x[k] for k in KEYS):x for x in xs}
    oi=index(op['rows']); fi=index(fc['rows']); ri={(x['supplier_ref'],x['offer_ref']):x for x in rev['rows']}
    def unique(xs,key):
        out={}; bad=set()
        for x in xs:
            k=key(x)
            if k in out and out[k]!=x:bad.add(k)
            else:out[k]=x
        return {k:v for k,v in out.items() if k not in bad}
    qi=unique(ctx['logistics'],lambda x:(x['supplier_ref'],x['offer_ref'])); ei=unique(ctx['extras'],lambda x:tuple(x[k] for k in KEYS)); result=[]
    for s in sr['summary']:
        k=tuple(s[a] for a in KEYS); o=oi[k]; f=fi[k]; r=ri[k[:2]]; q=qi.get(k[:2]); e=ei.get(k); flags=[]; sim=None; costs=None
        if any(v is None for v in p.values()):flags.append('CAPITAL_POLICY_INCOMPLETE')
        needed=(o['operating_evidence'],o['contribution_after_operating'],o['storage_net'],f['combined_upfront_eur'],f['available_eur'],f['tier_charge'],r['net_revenue'],r['fee_cash'],policy['fixed_overhead'])
        if q is None or e is None or any(v is None for v in needed) or any(q[x] is None for x in ('moq_packs','lead_days','fx_eur_per_currency')):flags.append('CAPITAL_EVIDENCE_INCOMPLETE')
        if not flags:
            rate=fx(q['fx_eur_per_currency']); n=q['moq_packs']; oe=o['operating_evidence']
            # Output VAT held aside, full marketplace fee cash withheld; no input VAT recovery scheduled.
            settlement=max(D(0),D(r['net_revenue'])-D(r['fee_cash']))
            fee_shortfall=max(D(0),D(r['fee_cash'])-D(r['net_revenue']))
            # Inbound/prep/packaging already paid in Phase B; only remaining charges here.
            deferred=D(f['tier_charge'])+amount(e['handling_net'])+amount(e['surcharge_net'])
            # Round VAT upward to avoid understating cash; do not credit it later.
            deferred+=ceil(deferred*amount(e['vat_percent'])/100)
            # Return cash loss excludes recovered inventory value, which is not cash.
            return_cash=max(D(0),D(o['refund_net_per_return'])-D(o['fee_credit_per_return'])+amount(oe['return_handling'])+D(o['disposal_per_return']))*amount(oe['return_percent'])/100
            buffer=1+D(p['operating_cash_buffer_percent'])/100
            dispatch=ceil((deferred+fee_shortfall+(D(o['advertising_net'])+return_cash+D(o['other_operating_net'])+D(o['nonreturn_inventory_loss_net']))*buffer)*rate)
            # Reserve storage for ALL purchased packs, including unsold stock, for at least horizon or existing holding estimate.
            holding=max(amount(oe['holding_months']),D(p['horizon_days'])/30)
            storage=ceil((amount(oe['storage_monthly'])*holding+amount(oe['extended_storage']))*n*buffer*rate)
            overhead=ceil(amount(policy['fixed_overhead'])*rate)
            receipt=(settlement*rate).quantize(D('.01'),rounding='ROUND_FLOOR')
            costs=dict(upfront_eur=f['combined_upfront_eur'],overhead_eur=fmt(overhead),storage_reserve_eur=fmt(storage),dispatch_cash_per_order_eur=fmt(dispatch),settlement_per_order_eur=fmt(receipt),available_eur=f['available_eur'],inventory_packs=n,lead_days=q['lead_days'])
            # Respect Phase D order cap even when daily rate would exceed it.
            cap=min(n,policy['orders']) if policy['orders'] is not None else 0
            # Simulate full inventory, but cap demand by explicit order limit.
            sim=simulate(quantity=n,lead=q['lead_days'],daily=p['daily_orders'],payout=p['payout_days'],horizon=p['horizon_days'],available=D(f['available_eur']),upfront=D(f['combined_upfront_eur']),overhead=overhead,storage=storage,dispatch=dispatch,settlement=receipt,order_cap=cap)
            if cap<n:flags.append('CAPITAL_ORDER_CAP_BELOW_BATCH')
            if sim is not None:
                if D(sim['peak_funding_gap_eur'])>0:flags.append('WORKING_CAPITAL_SHORTFALL')
                if D(sim['sell_through_percent'])<p['minimum_sell_through_percent']:flags.append('LOW_SELL_THROUGH')
                if sim['sustained_cash_recovery_day'] is None or sim['sustained_cash_recovery_day']>p['maximum_recovery_days']:flags.append('SLOW_OR_UNRECOVERED_CAPITAL')
                if not sim['completed_cycle']:flags.append('INCOMPLETE_CAPITAL_CYCLE')
        decision='Rejected' if s['decision']=='Rejected' or 'WORKING_CAPITAL_SHORTFALL' in flags else 'Review' if s['decision']!='Synthetic stress candidate' or flags else 'Synthetic capital candidate'
        result.append(dict(**{a:s[a] for a in KEYS},stress_decision=s['decision'],stress_failed_scenarios=s['failed_scenarios'],decision=decision,reasons=sorted(set(flags+o['reasons'])),cash_inputs=costs,simulation=sim,**SAFETY))
    return dict(phase='3.4F',mode='SYNTHETIC_OFFLINE_ONLY',market=sr['market'],engine=sr['engine'],currency=sr['currency'],capital_policy=p,rows=result,counts=dict(Counter(r['decision'] for r in result)),**SAFETY)

def demo():
    cases={}
    for name,market,engine,channel,changes in [('irish_amazon','IE','RESELLING','AMAZON',{}),('uk_fba','UK','FBA_LAUNCH','AMAZON',{}),('irish_ebay','IE','RESELLING','EBAY',{}),('slow_sales','IE','RESELLING','AMAZON',{'daily_orders':1,'horizon_days':60}),('long_payout','IE','RESELLING','AMAZON',{'payout_days':60}),('missing_payout','IE','RESELLING','AMAZON',{'payout_days':None}),('zero_sales','IE','RESELLING','AMAZON',{'daily_orders':0})]:
        rows,c=inputs(market,engine,channel); cases[name]=assess(rows,policy=policy_fixture(c),capital_policy=dict(policy_for(c),**changes),**c)
    return dict(phase='3.4F',mode='SYNTHETIC_OFFLINE_ONLY',cases=cases,**SAFETY)
if __name__=='__main__':print(json.dumps(demo(),indent=2,allow_nan=False))
