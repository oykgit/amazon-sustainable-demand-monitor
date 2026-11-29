"""Offline incremental operating costs per dispatched one-pack order."""
import json
from collections import Counter
from datetime import timedelta
from decimal import Decimal
from phase34b_fulfilment import assess as fulfilment, fulfilment_fixture, SAFETY
from phase34a_revenue import amount, pct, rounded, fmt, financial_fixture
from phase31d_offers import timestamp
from phase33e_suppliers import fixtures
from phase33f_logistics import logistics_fixture

SAFETY={**SAFETY,'operating_costs_verified':False,'return_rates_verified':False,'advertising_verified':False}
KEYS=('supplier_ref','offer_ref','target_asin','market','currency','marketplace','method')
PERCENT=('acos_percent','paid_share_percent','return_percent','refund_share_percent','fee_credit_percent','resellable_percent','salvage_percent')
COST=('storage_monthly','holding_months','extended_storage','return_handling','disposal_per_unsellable_return','nonreturn_inventory_loss_net','other_net')
FIELDS=set(KEYS+PERCENT+COST+('scope','observed_at','cost_basis','ad_basis'))

def assess(rows, *, operating, **ctx):
    report=fulfilment(rows,**ctx); now=timestamp(ctx['as_of']); sale=ctx['sale']
    gross=None if sale['gross_item'] is None or sale['gross_shipping'] is None else amount(sale['gross_item'])+amount(sale['gross_shipping'])
    known={tuple(r[k] for k in KEYS):r for r in report['rows']}
    if type(operating) is not list or len(operating)>2000: raise ValueError('INVALID_OPERATING_BATCH')
    quotes={}; conflicts=set(); duplicates=0
    for q in operating:
        if type(q) is not dict or set(q)!=FIELDS or q['scope']!='SYNTHETIC_OPERATING_COSTS': raise ValueError('INVALID_OPERATING_QUOTE')
        key=tuple(q[k] for k in KEYS)
        if key not in known: raise ValueError('OPERATING_SCOPE_MISMATCH')
        if q['cost_basis']!='INCREMENTAL_NET_AFTER_FULFILMENT': raise ValueError('OPERATING_COST_OVERLAP_UNRESOLVED')
        if q['ad_basis'] not in ('GROSS_ORDER','NET_ORDER'): raise ValueError('INVALID_AD_BASIS')
        if timestamp(q['observed_at'])>now: raise ValueError('FUTURE_OPERATING_QUOTE')
        for k in PERCENT: pct(q[k])
        for k in COST: amount(q[k])
        if q['holding_months'] is not None and amount(q['holding_months'])>36: raise ValueError('INVALID_HOLDING_PERIOD')
        if key in quotes:
            if quotes[key]==q: duplicates+=1
            else: conflicts.add(key)
        else: quotes[key]=q
    result=[]
    for key,r in known.items():
        q=quotes.get(key); local=[]; ads=storage=returns=other=total=remaining=refund=credit=inventory=loss=disposal=nonreturn=None
        if key in conflicts: local.append('CONFLICTING_OPERATING_QUOTE')
        elif q is None: local.append('OPERATING_QUOTE_MISSING')
        elif now-timestamp(q['observed_at'])>timedelta(days=30): local.append('STALE_OPERATING_QUOTE')
        elif any(q[k] is None for k in PERCENT+COST): local.append('OPERATING_COST_INCOMPLETE')
        elif any(r[k] is None for k in ('net_revenue','fee_net','net_landed_per_pack','remaining_contribution')) or gross is None: local.append('UPSTREAM_FINANCIALS_INCOMPLETE')
        else:
            p={k:pct(q[k])/100 for k in PERCENT}; c={k:amount(q[k]) for k in COST}
            rev=Decimal(r['net_revenue']); fee=Decimal(r['fee_net']); landed=Decimal(r['net_landed_per_pack'])
            ads=rounded((gross if q['ad_basis']=='GROSS_ORDER' else rev)*p['acos_percent']*p['paid_share_percent'])
            storage=rounded(c['storage_monthly']*c['holding_months']+c['extended_storage'])
            # Incremental return loss relative to successful order. Original outbound and stock costs already deducted.
            refund=rounded(rev*p['refund_share_percent']); credit=rounded(fee*p['fee_credit_percent'])
            inventory=rounded(landed*(p['resellable_percent']+(1-p['resellable_percent'])*p['salvage_percent']))
            disposal=rounded(c['disposal_per_unsellable_return']*(1-p['resellable_percent']))
            loss=refund-credit-inventory+c['return_handling']+disposal
            # Conservative: never treat returns as incremental profit.
            returns=rounded(max(Decimal(0),loss)*p['return_percent'])
            other=c['other_net']; nonreturn=c['nonreturn_inventory_loss_net']; total=ads+storage+returns+other+nonreturn; remaining=Decimal(r['remaining_contribution'])-total
            if remaining<=0: local.append('NONPOSITIVE_AFTER_OPERATING_COSTS')
        decision='Rejected' if r['decision']=='Rejected' or 'NONPOSITIVE_AFTER_OPERATING_COSTS' in local else 'Review' if r['decision']!='Synthetic fulfilment candidate' or local or remaining is None else 'Synthetic operating candidate'
        result.append(dict(**{k:r[k] for k in KEYS+('engine','category','net_revenue','fee_net','net_landed_per_pack','remaining_contribution','combined_upfront_eur','available_eur')},upstream_decision=r['decision'],decision=decision,reasons=sorted(set(r['reasons']+local)),advertising_net=fmt(ads),storage_net=fmt(storage),refund_net_per_return=fmt(refund),fee_credit_per_return=fmt(credit),inventory_recovery_per_return=fmt(inventory),disposal_per_return=fmt(disposal),incremental_loss_per_return=fmt(loss),expected_return_loss=fmt(returns),nonreturn_inventory_loss_net=fmt(nonreturn),other_operating_net=fmt(other),operating_evidence=q if key not in conflicts else None,total_operating_net=fmt(total),contribution_after_operating=fmt(remaining),**SAFETY))
    return dict(phase='3.4C',mode='SYNTHETIC_OFFLINE_ONLY',market=report['market'],engine=report['engine'],currency=report['currency'],rows=result,counts=dict(Counter(r['decision'] for r in result)),duplicate_quotes=duplicates,conflicting_quotes=len(conflicts),**SAFETY)

def operating_fixture(ctx,sale,extras):
    return [dict(**{k:e[k] for k in KEYS},scope='SYNTHETIC_OPERATING_COSTS',observed_at=ctx['observed_at'],cost_basis='INCREMENTAL_NET_AFTER_FULFILMENT',ad_basis='GROSS_ORDER',acos_percent='15',paid_share_percent='40',return_percent='5',refund_share_percent='100',fee_credit_percent='80',resellable_percent='60',salvage_percent='0',storage_monthly='0.15',holding_months='2',extended_storage='0',return_handling='1',disposal_per_unsellable_return='0.50',nonreturn_inventory_loss_net='0',other_net='0.50') for e in extras]

def inputs(market='IE',engine='RESELLING',channel='AMAZON'):
    rows,c=fixtures(market,engine); q=logistics_fixture(c); s,f=financial_fixture(c,channel); schedules,extras=fulfilment_fixture(c,s,q)
    return rows,dict(**c,sale=s,fee=f,logistics=q,schedules=schedules,extras=extras,operating=operating_fixture(c,s,extras))

def demo():
    cases={}
    for name in ('irish_amazon','uk_fba','irish_ebay','missing_cost','high_ads','high_returns','extended_storage','missing_quote'):
        rows,c=inputs('UK','FBA_LAUNCH') if name=='uk_fba' else inputs(channel='EBAY' if name=='irish_ebay' else 'AMAZON')
        changes={'missing_cost':{'holding_months':None},'high_ads':{'acos_percent':'100','paid_share_percent':'100'},'high_returns':{'return_percent':'80','resellable_percent':'0'},'extended_storage':{'extended_storage':'10'}}
        if name in changes: c['operating']=[dict(q,**changes[name]) for q in c['operating']]
        if name=='missing_quote': c['operating']=[]
        cases[name]=assess(rows,**c)
    return dict(phase='3.4C',mode='SYNTHETIC_OFFLINE_ONLY',cases=cases,**SAFETY)
if __name__=='__main__': print(json.dumps(demo(),indent=2,allow_nan=False))
