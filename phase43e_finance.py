"""Offline integrated quotation, compliance, cost and cash comparison.
All cost inputs explicitly synthetic; no purchases, provider access or writes.
"""
from decimal import Decimal as D, ROUND_CEILING
from copy import deepcopy
from collections import Counter
import json
from phase43a_foundation import SAFETY, business, STRATEGIES, METHODS
from phase43b_strategy import number, compare, fixture as strategy_fixture, AS_OF
from phase43c_suppliers import assess as supplier_assess, COSTS
from phase43d_development import assess as development_assess, fixture as development_fixture, quote_fingerprint
from phase34d_metrics import model, first_price
from phase34f_capital import simulate
from phase34a_revenue import rounded, fmt

# EUR-normalized cost contract. All figures gross cash except output VAT rate.
# No VAT recovery assumed; no residual stock valuation or future receipts in profit.
COST_FIELDS=('price','output_vat_percent','referral_percent','referral_minimum','referral_fixed','fee_vat_percent','fulfilment','advertising_percent','return_percent','return_handling','storage_batch','administration','software','insurance','accounting','trademark','other_fixed','other_per_order')
FIELDS=set(COST_FIELDS)|{'kind','source','quote_fingerprint','revision','currency','daily_orders','payout_days','observed_on','market','strategy','method','product_id','reference_id'}

def assess(args,quotes,checks,reviews,cost,*,as_of,revision,inventory_country,product_identity=None,spec_id=None,budget=750,reserve=20):
    kw=dict(as_of=as_of,product_identity=product_identity,spec_id=spec_id,budget=budget,reserve=reserve)
    dev=development_assess(*args,quotes,checks,reviews,revision=revision,inventory_country=inventory_country,**kw)
    result=dict(scope=dev['scope'],development_status=dev['status'],finance=None,purchase_quantity=0,commercial_recommendation_allowed=False,**SAFETY)
    if dev['status']!='OFFLINE_SCREEN_READY': return dict(result,status='REJECT' if dev['status']=='REJECT' else 'DEFER',reason='UPSTREAM_GATE')
    sup=supplier_assess(*args,quotes,**kw); pref=sup['offline_preference']; q=next(x['evidence'] for x in sup['offers'] if all(x[k]==v for k,v in pref.items()))
    try:
        m,s,method,t,r,_=args
        if type(cost) is not dict or set(cost)!=FIELDS or tuple(cost[k] for k in ('market','strategy','method','product_id','reference_id'))!=(m,s,method,t,r) or cost['kind']!='SYNTHETIC' or cost['currency']!='EUR' or cost['observed_on']!=as_of or cost['revision']!=revision or cost['quote_fingerprint']!=quote_fingerprint(q) or not isinstance(cost['source'],str) or not cost['source'].strip(): raise ValueError('COST_SCOPE_OR_EVIDENCE')
        c={k:number(cost[k]) for k in COST_FIELDS}
        if any(v<0 for v in c.values()) or c['price']<=0 or any(c[k]>100 for k in ('output_vat_percent','referral_percent','fee_vat_percent','advertising_percent','return_percent')): raise ValueError('INVALID_COST')
        daily,payout=cost['daily_orders'],cost['payout_days']
        if type(daily) is not int or not 1<=daily<=10000 or type(payout) is not int or not 0<=payout<=180: raise ValueError('INVALID_CASH_POLICY')
        qty=q['quantity']; available=D(business(budget,reserve)['available_eur']); upfront=D(next(x['sourcing_cash_eur'] for x in sup['offers'] if all(x[k]==v for k,v in pref.items())))
        fixed=sum(c[k] for k in ('administration','software','insurance','accounting','trademark','other_fixed'))
        # Sourcing costs (including VAT cash, samples, branding and testing) are counted once, at batch level.
        def scenario(price,fulfilment,ads,returns,orders,up):
            sale=dict(gross_shipping='0',output_vat_percent=str(c['output_vat_percent']),vat_status='REGISTERED')
            fee=dict(basis='GROSS_ORDER',percent=str(c['referral_percent']),minimum=str(c['referral_minimum']),fixed=str(c['referral_fixed']),fee_vat_percent=str(c['fee_vat_percent']),fee_vat_recovery_percent='0')
            op=dict(ad_basis='GROSS_ORDER',acos_percent=str(ads),paid_share_percent='100',storage_monthly='0',holding_months='0',extended_storage='0',refund_share_percent='100',fee_credit_percent='0',resellable_percent='0',salvage_percent='0',return_handling=str(c['return_handling']),disposal_per_unsellable_return='0',return_percent=str(returns),other_net=str(c['other_per_order']),nonreturn_inventory_loss_net='0')
            net=price-rounded(price*c['output_vat_percent']/(100+c['output_vat_percent']))
            referral=max(rounded(price*c['referral_percent']/100),c['referral_minimum'])+c['referral_fixed']; referral+=rounded(referral*c['fee_vat_percent']/100)
            contribution=model(price,D(0),sale,fee,op,fulfilment)
            # Settlement is net revenue less fee; remaining per-order cost paid before settlement.
            settlement=max(D(0),net-referral); dispatch=settlement-contribution
            sim=simulate(quantity=qty,lead=q['lead_days'],daily=daily,payout=payout,horizon=90,available=available,upfront=up,overhead=fixed,storage=c['storage_batch'],dispatch=dispatch,settlement=settlement,order_cap=orders)
            sold=sim['sold_orders']; profit=contribution*sold-up-fixed-c['storage_batch']
            target=(up+fixed+c['storage_batch'])/sold if sold else None
            be=first_price(lambda p:model(p,D(0),sale,fee,op,fulfilment)-target) if target is not None else None
            return dict(price=fmt(price),profit=fmt(profit),profit_per_sold_unit=fmt(profit/sold) if sold else None,margin_percent=fmt(profit/(net*sold)*100) if sold and net>0 else None,break_even_price=fmt(be),break_even_units=int(((up+fixed+c['storage_batch'])/contribution).to_integral_value(rounding=ROUND_CEILING)) if contribution>0 else None,**{k:sim[k] for k in ('sold_orders','remaining_inventory','peak_cash_committed_eur','peak_funding_gap_eur','sustained_cash_recovery_day','sell_through_percent','unsettled_receipts_eur')})
        base=scenario(c['price'],c['fulfilment'],c['advertising_percent'],c['return_percent'],qty,upfront)
        down=scenario(rounded(c['price']*D('.9')),rounded(c['fulfilment']*D('1.15')),min(D(100),c['advertising_percent']+5),min(D(100),c['return_percent']+5),qty*80//100,rounded(upfront*D('1.1')))
        peak=max(D(x['peak_cash_committed_eur']) for x in (base,down)); profit=D(down['profit']); f=dict(currency='EUR',horizon_days=90,quantity=qty,moq=q['moq'],peak_cash=fmt(peak),base_profit=base['profit'],downside_profit=down['profit'])
        result.update(finance=f,base=base,downside=down,sourcing_cash=fmt(upfront),fixed_costs=fmt(fixed),storage_batch=fmt(c['storage_batch']),cost_evidence=deepcopy(cost),quote=q,downside_return_percent=fmt(profit/peak*100) if peak>0 else None)
        return dict(result,status='REJECT' if min(D(base['profit']),profit)<=0 else 'DEFER' if peak>available else 'OFFLINE_FINANCIAL_CANDIDATE',reason='NONPOSITIVE_PROFIT' if min(D(base['profit']),profit)<=0 else 'CAPITAL_LIMIT' if peak>available else 'SYNTHETIC_ONLY')
    except (ValueError,TypeError,KeyError,ArithmeticError): return dict(result,status='DEFER',reason='INVALID_OR_MISSING_COST_EVIDENCE')

def fixture(market='UK',strategy='GENERIC',method='FBA'):
    args,qs,checks,reviews,kw=development_fixture(market,strategy)
    args=list(args); args[2]=method; q=qs[0]; q['method']=method
    for check in checks: check.update(method=method,quote_fingerprint=quote_fingerprint(q))
    m,s,method,t,r,_=args
    c=dict.fromkeys(COST_FIELDS,'0'); c.update(price='35',output_vat_percent='20',referral_percent='15',fee_vat_percent='20',fulfilment='3',advertising_percent='5',return_percent='2',return_handling='1',storage_batch='10',administration='10',software='10',insurance='10',accounting='10',other_per_order='0.5',kind='SYNTHETIC',source='fixture:43e',quote_fingerprint=quote_fingerprint(q),revision=kw['revision'],currency='EUR',daily_orders=3,payout_days=7,observed_on=AS_OF,market=m,strategy=s,method=method,product_id=t,reference_id=r)
    return args,qs,checks,reviews,c,kw

def integrated_compare(market,reference,targets,classifications,claims,inputs,*,as_of,budget=750,reserve=20):
    # Never accept caller-supplied financial summaries as integrated evidence.
    from phase43b_strategy import PAIRS
    if set(inputs)-set(PAIRS): raise ValueError('INVALID_ALTERNATIVE_SCOPE')
    revised=deepcopy(claims); results=[]
    for key in PAIRS:
        s,m=key
        if key in revised: revised[key]['finance']=None
        if key not in inputs: continue
        q,ch,reviews,cost,kw=inputs[key]
        if set(kw)!={'revision','inventory_country','product_identity','spec_id'}: raise ValueError('INVALID_INPUT_SCOPE')
        a=(market,s,m,targets[s],reference,classifications)
        row=assess(a,q,ch,reviews,cost,as_of=as_of,budget=budget,reserve=reserve,**kw); results.append(row)
        if key in revised and row['finance'] is not None: revised[key]['finance']=row['finance']
        # Preserve upstream rejection/defer even if the strategy claim is positive.
        if key in revised and row['status']=='REJECT': revised[key]['checks']['preliminary_compliance']=False
    out=compare(market,reference,targets,classifications,revised,as_of=as_of,budget=budget,reserve=reserve)
    return dict(out,integrated_financial_assessments=results)

def report():
    cases=[]
    for market in ('UK','IE'):
        for strategy in STRATEGIES:
            for method in METHODS:
                a,q,ch,r,c,k=fixture(market,strategy,method); cases.append(assess(a,q,ch,r,c,**k))
    comparisons=[]
    for market in ('UK','IE'):
        m,ref,targets,classes,claims=strategy_fixture(market); inputs={}
        for s in STRATEGIES:
            for method in METHODS:
                a,q,ch,r,c,k=fixture(market,s,method)
                c['price']='37' if s=='GENERIC' and method=='FBM' else '35'
                inputs[s,method]=(q,ch,r,c,{x:v for x,v in k.items() if x!='as_of'})
        comparisons.append(integrated_compare(m,ref,targets,classes,claims,inputs,as_of=AS_OF))
    return dict(comparisons=comparisons,phase='4.3E',mode='SYNTHETIC_OFFLINE_ONLY',cases=cases,counts=dict(Counter(x['status'] for x in cases)),remaining_gates=['LIVE_COST_AND_TAX_EVIDENCE','FULL_PHASE34_SCHEDULE_ADAPTER','QUANTITY_OPTIMIZATION','PORTFOLIO_ALLOCATION','LIVE_PATH_INTEGRATION'],**SAFETY)
if __name__=='__main__': print(json.dumps(report(),indent=2,allow_nan=False))
