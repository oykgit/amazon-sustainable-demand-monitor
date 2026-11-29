"""Offline financial metrics, bounded cent-grid sensitivity and decision preservation."""
import json
from collections import Counter
from decimal import Decimal, ROUND_CEILING
from phase34c_operating import assess as operating, inputs, SAFETY, KEYS
from phase34a_revenue import amount, pct, rounded, fmt
from phase33f_logistics import fx

D=Decimal
SAFETY={**SAFETY,'roi_verified':False,'break_even_verified':False}
POLICY_FIELDS={'scope','market','currency','engine','fixed_overhead','orders','minimum_contribution','minimum_margin_percent','fba_baseline_floor'}

def policy_fixture(ctx):
    s=ctx['sale']; fba=ctx['engine']=='FBA_LAUNCH'
    return dict(scope='SYNTHETIC_METRICS_POLICY',market=s['market'],currency=s['currency'],engine=ctx['engine'],fixed_overhead='100',orders=100,minimum_contribution='2',minimum_margin_percent='15',fba_baseline_floor='7' if fba and s['market']=='UK' else None)

def model(item, landed, sale, fee, op, fulfilment):
    """Replay A-C arithmetic with fixed fulfilment and cost assumptions."""
    gross=item+amount(sale['gross_shipping']); tax=pct(sale['output_vat_percent'])
    net=gross-rounded(gross*tax/(100+tax)) if sale['vat_status']=='REGISTERED' else gross
    base=gross if fee['basis']=='GROSS_ORDER' else net
    f=max(rounded(base*pct(fee['percent'])/100),amount(fee['minimum']))+amount(fee['fixed'])
    vat=rounded(f*pct(fee['fee_vat_percent'])/100); f+=vat-rounded(vat*pct(fee['fee_vat_recovery_percent'])/100)
    p=lambda k:pct(op[k])/100
    c=lambda k:amount(op[k])
    ads=rounded((gross if op['ad_basis']=='GROSS_ORDER' else net)*p('acos_percent')*p('paid_share_percent'))
    storage=rounded(c('storage_monthly')*c('holding_months')+c('extended_storage'))
    loss=rounded(net*p('refund_share_percent'))-rounded(f*p('fee_credit_percent'))-rounded(landed*(p('resellable_percent')+(1-p('resellable_percent'))*p('salvage_percent')))+c('return_handling')+rounded(c('disposal_per_unsellable_return')*(1-p('resellable_percent')))
    return net-f-landed-fulfilment-ads-storage-rounded(max(D(0),loss)*p('return_percent'))-c('other_net')-c('nonreturn_inventory_loss_net')

def first_price(fn, limit=10000):
    # Exhaustive cents; no monotonicity assumption under rounding or fee minimums.
    for i in range(1,limit+1):
        x=D(i)/100
        if fn(x)>=0:return x
    return None

def max_landed(fn, limit=10000):
    for i in range(limit,-1,-1):
        x=D(i)/100
        if fn(x)>=0:return x
    return None

def assess(rows, *, policy, **ctx):
    report=operating(rows,**ctx); sale=ctx['sale']; fee=ctx['fee']
    if type(policy) is not dict or set(policy)!=POLICY_FIELDS or (policy['scope'],policy['market'],policy['currency'],policy['engine'])!=('SYNTHETIC_METRICS_POLICY',report['market'],report['currency'],report['engine']):raise ValueError('METRICS_POLICY_SCOPE_MISMATCH')
    fixed=amount(policy['fixed_overhead']); orders=policy['orders']; floor=amount(policy['minimum_contribution']); margin_floor=pct(policy['minimum_margin_percent']); fba_floor=amount(policy['fba_baseline_floor'])
    if orders is not None and (type(orders) is not int or not 1<=orders<=10000):raise ValueError('INVALID_ORDER_SCENARIO')
    if report['engine']=='RESELLING' and fba_floor is not None:raise ValueError('UNEXPECTED_FBA_FLOOR')
    if report['engine']=='FBA_LAUNCH' and report['market']=='IE' and fba_floor is not None:raise ValueError('UNCALIBRATED_IE_FBA_FLOOR')
    quotes={}; conflicts=set()
    for q in ctx['logistics']:
        k=(q['supplier_ref'],q['offer_ref'])
        if k in quotes and quotes[k]!=q:conflicts.add(k)
        else:quotes[k]=q
    result=[]
    for r in report['rows']:
        local=[]; unit=margin=total=earnings=ratio=be_orders=be_price=ceiling=None; actual_orders=None
        k=(r['supplier_ref'],r['offer_ref']); q=quotes.get(k) if k not in conflicts else None
        if None in (fixed,orders,floor,margin_floor):local.append('METRICS_POLICY_INCOMPLETE')
        if report['engine']=='FBA_LAUNCH' and fba_floor is None:local.append('FBA_BASELINE_FLOOR_UNCALIBRATED')
        if r['contribution_after_operating'] is None:local.append('UPSTREAM_FINANCIALS_INCOMPLETE')
        else:
            unit=D(r['contribution_after_operating']); net=D(r['net_revenue']); landed=D(r['net_landed_per_pack']); before=D(r['remaining_contribution'])
            margin=unit/net*100 if net>0 else None
            if floor is not None and unit<floor:local.append('MINIMUM_CONTRIBUTION_NOT_MET')
            if margin_floor is not None and (margin is None or margin<margin_floor):local.append('MINIMUM_MARGIN_NOT_MET')
            if fba_floor is not None and before<fba_floor:local.append('FBA_BASELINE_FLOOR_NOT_MET')
            if fixed is not None and unit>0:be_orders=int((fixed/unit).to_integral_value(rounding=ROUND_CEILING))
            if q is not None and q['moq_packs'] is not None and orders is not None:
                actual_orders=min(orders,q['moq_packs'])
                total=unit*actual_orders
                if fixed is not None:
                    earnings=total-fixed
                    if earnings<=0:local.append('NONPOSITIVE_SCENARIO_EARNINGS')
                    rate=fx(q['fx_eur_per_currency']); cash=r['combined_upfront_eur']
                    if rate is not None and cash is not None and D(cash)>0:ratio=earnings*rate/D(cash)*100
            else:local.append('ORDER_SCENARIO_UNAVAILABLE')
            # Search only complete eligible upstream rows; rejected/review rows cannot progress.
            if r['decision']=='Synthetic operating candidate' and actual_orders and fixed is not None:
                fulfilment=net-D(r['fee_net'])-landed-before
                op=r['operating_evidence']; item=amount(sale['gross_item'])
                replay=lambda price,cost:model(price,cost,sale,fee,op,fulfilment)
                if replay(item,landed)!=unit:raise ValueError('BASELINE_REPLAY_MISMATCH')
                target=fixed/D(actual_orders)
                be_price=first_price(lambda p:replay(p,landed)-target)
                # Bound to net revenue + fixed search cap, economic cost only (not cash affordability).
                ceiling=max_landed(lambda cost:replay(item,cost)-target, min(10000,int(net*100)))
                if be_price is None or ceiling is None:local.append('BREAK_EVEN_OUTSIDE_SEARCH_RANGE')
        hard={'MINIMUM_CONTRIBUTION_NOT_MET','MINIMUM_MARGIN_NOT_MET','FBA_BASELINE_FLOOR_NOT_MET','NONPOSITIVE_SCENARIO_EARNINGS'}
        decision='Rejected' if r['decision']=='Rejected' or hard.intersection(local) else 'Review' if r['decision']!='Synthetic operating candidate' or local else 'Synthetic metrics candidate'
        result.append(dict(**{k:r[k] for k in KEYS+('engine','category','net_revenue','combined_upfront_eur','available_eur')},upstream_decision=r['decision'],decision=decision,reasons=sorted(set(r['reasons']+local)),contribution_per_order=fmt(unit),margin_percent=fmt(margin),scenario_orders=actual_orders,allocated_overhead=fmt(fixed),scenario_contribution=fmt(total),scenario_earnings_before_income_tax=fmt(earnings),earnings_to_initial_cash_percent=fmt(ratio),break_even_orders=be_orders,break_even_item_price=fmt(be_price),max_economic_landed_cost=fmt(ceiling),**SAFETY))
    return dict(phase='3.4D',mode='SYNTHETIC_OFFLINE_ONLY',market=report['market'],engine=report['engine'],currency=report['currency'],policy=policy,rows=result,counts=dict(Counter(r['decision'] for r in result)),**SAFETY)

def demo():
    cases={}
    for name in ('irish_amazon','uk_fba','irish_ebay','missing_overhead','high_overhead','strict_margin','low_volume'):
        rows,c=inputs('UK','FBA_LAUNCH') if name=='uk_fba' else inputs(channel='EBAY' if name=='irish_ebay' else 'AMAZON'); p=policy_fixture(c)
        if name=='missing_overhead':p['fixed_overhead']=None
        if name=='high_overhead':p['fixed_overhead']='1000'
        if name=='strict_margin':p['minimum_margin_percent']='35'
        if name=='low_volume':p['orders']=10
        cases[name]=assess(rows,policy=p,**c)
    return dict(phase='3.4D',mode='SYNTHETIC_OFFLINE_ONLY',cases=cases,**SAFETY)
if __name__=='__main__':print(json.dumps(demo(),indent=2,allow_nan=False))
