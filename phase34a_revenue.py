"""Offline revenue and marketplace fee arithmetic; no provider or tax authority access."""
import json
from decimal import Decimal, ROUND_HALF_UP
from datetime import timedelta
from collections import Counter
from phase31d_offers import money, timestamp
from phase33g_dashboard import assess as upstream, safe, ZERO, FALSE
from phase33e_suppliers import fixtures
from phase33f_logistics import logistics_fixture

MARKETS={'UK':'GBP','IE':'EUR'}
SAFETY={**{k:0 for k in ZERO},**{k:False for k in FALSE},'fee_schedule_verified':False,'tax_treatment_verified':False,'profitability_verified':False}
PRICE_FIELDS={'scope','market','currency','engine','target_asin','marketplace','category','observed_at','gross_item','gross_shipping','vat_status','output_vat_percent'}
FEE_FIELDS={'scope','market','currency','marketplace','category','observed_at','effective_from','effective_until','basis','percent','minimum','fixed','fee_vat_percent','fee_vat_recovery_percent'}

def amount(x): return None if x is None else money(x)
def pct(x):
    n=amount(x)
    if n is not None and n>100: raise ValueError('INVALID_PERCENT')
    return n

def rounded(n): return n.quantize(Decimal('.01'),rounding=ROUND_HALF_UP)
def fmt(n): return None if n is None else str(rounded(n))

def assess(rows, *, sale, fee, logistics, budget_eur='750', reserve_percent=20, **ctx):
    """Recompute upstream decisions; apply one scoped synthetic sale and fee schedule.
    Flat ad valorem rate with minimum plus fixed per one-pack order only.
    All prices are gross; acquisition cost is already net of supported recoverable VAT.
    """
    report=upstream(rows,logistics=logistics,budget_eur=budget_eur,reserve_percent=reserve_percent,**ctx); safe(report)
    now=timestamp(ctx['as_of']); market=report['market']; engine=report['engine']; currency=MARKETS[market]; asin=ctx['target']['asin']
    if type(sale) is not dict or set(sale)!=PRICE_FIELDS: raise ValueError('INVALID_SALE')
    if (sale['scope'],sale['market'],sale['currency'],sale['engine'],sale['target_asin'])!=('SYNTHETIC_SALE',market,currency,engine,asin): raise ValueError('SALE_SCOPE_MISMATCH')
    if sale['marketplace'] not in ('AMAZON','EBAY') or type(sale['category']) is not str or not sale['category'].strip(): raise ValueError('INVALID_CHANNEL_CATEGORY')
    if engine=='FBA_LAUNCH' and sale['marketplace']!='AMAZON': raise ValueError('FBA_CHANNEL_MISMATCH')
    seen=timestamp(sale['observed_at']); reasons=[]
    if seen>now: raise ValueError('FUTURE_SALE')
    if now-seen>timedelta(hours=24): reasons.append('STALE_SALE')
    item,shipping=amount(sale['gross_item']),amount(sale['gross_shipping']); tax=pct(sale['output_vat_percent'])
    status=sale['vat_status']
    if status not in ('REGISTERED','NOT_REGISTERED','UNKNOWN'): raise ValueError('INVALID_VAT_STATUS')
    if status!='REGISTERED' and tax is not None: raise ValueError('UNEXPECTED_OUTPUT_VAT_RATE')
    gross=net=output=None
    if item is None or shipping is None: reasons.append('SALE_PRICE_INCOMPLETE')
    elif item<=0: raise ValueError('NONPOSITIVE_ITEM_PRICE')
    elif 'STALE_SALE' not in reasons: gross=item+shipping
    if status=='UNKNOWN' or (status=='REGISTERED' and tax is None): reasons.append('OUTPUT_VAT_UNKNOWN')
    elif gross is not None:
        output=rounded(gross*tax/(100+tax)) if status=='REGISTERED' else Decimal(0); net=gross-output
    fee_base=referral=fee_net=fee_cash=fee_vat=fee_recoverable=None
    if fee is None: reasons.append('FEE_SCHEDULE_MISSING')
    else:
        if type(fee) is not dict or set(fee)!=FEE_FIELDS: raise ValueError('INVALID_FEE')
        if (fee['scope'],fee['market'],fee['currency'],fee['marketplace'],fee['category'])!=('SYNTHETIC_FEE',market,currency,sale['marketplace'],sale['category']): raise ValueError('FEE_SCOPE_MISMATCH')
        observed,start,end=map(timestamp,(fee['observed_at'],fee['effective_from'],fee['effective_until']))
        if observed>now or start>=end: raise ValueError('INVALID_FEE_DATES')
        if not start<=now<end or now-observed>timedelta(days=30): reasons.append('FEE_SCHEDULE_STALE_OR_INACTIVE')
        if fee['basis'] not in ('GROSS_ORDER','NET_ORDER'): raise ValueError('INVALID_FEE_BASIS')
        rate,minimum,fixed,vat,recovery=pct(fee['percent']),amount(fee['minimum']),amount(fee['fixed']),pct(fee['fee_vat_percent']),pct(fee['fee_vat_recovery_percent'])
        if status=='NOT_REGISTERED' and recovery not in (None,0): raise ValueError('INVALID_FEE_VAT_RECOVERY')
        if None in (rate,minimum,fixed,vat,recovery): reasons.append('FEE_COMPONENT_INCOMPLETE')
        elif status!='UNKNOWN' and 'FEE_SCHEDULE_STALE_OR_INACTIVE' not in reasons:
            fee_base=gross if fee['basis']=='GROSS_ORDER' else net
            if fee_base is not None:
                referral=max(rounded(fee_base*rate/100),minimum)
                base=referral+fixed; fee_vat=rounded(base*vat/100); fee_recoverable=rounded(fee_vat*recovery/100)
                fee_cash=base+fee_vat; fee_net=fee_cash-fee_recoverable
    results=[]
    for r in report['rows']:
        safe(dict(mode=report['mode'],**r))
        flags=sorted(set(r['reasons']+reasons)); landed=amount(r['net_landed_per_pack'])
        if landed is None: flags.append('LANDED_COST_UNKNOWN')
        # Upstream landed cost assumes its own VAT recovery evidence; nonregistered seller cannot reuse it blindly.
        if status=='NOT_REGISTERED':
            flags.append('ACQUISITION_VAT_RECONCILIATION_REQUIRED'); landed=None
        subtotal=None if None in (net,fee_net,landed) else net-fee_net-landed
        if subtotal is not None and subtotal<=0: flags.append('NONPOSITIVE_PARTIAL_CONTRIBUTION')
        decision='Rejected' if r['decision']=='Rejected' or subtotal is not None and subtotal<=0 else 'Review' if r['decision']!='Candidate' or flags or subtotal is None else 'Synthetic partial candidate'
        results.append(dict(supplier_ref=r['supplier_ref'],offer_ref=r['offer_ref'],target_asin=asin,market=market,engine=engine,currency=currency,marketplace=sale['marketplace'],category=sale['category'],upstream_decision=r['decision'],decision=decision,reasons=sorted(set(flags)),gross_revenue=fmt(gross),output_vat=fmt(output),net_revenue=fmt(net),fee_basis=fmt(fee_base),referral_fee=fmt(referral),fee_vat=fmt(fee_vat),fee_vat_recoverable=fmt(fee_recoverable),fee_cash=fmt(fee_cash),fee_net=fmt(fee_net),net_landed_per_pack=fmt(landed),partial_contribution=fmt(subtotal),cash_required_eur=r['cash_required_eur'],available_eur=r['available_eur'],**SAFETY))
    return dict(phase='3.4A',mode='SYNTHETIC_OFFLINE_ONLY',market=market,engine=engine,currency=currency,as_of=ctx['as_of'],rows=results,counts=dict(Counter(r['decision'] for r in results)),**SAFETY)

def financial_fixture(ctx,marketplace='AMAZON'):
    market=ctx['market']; currency=MARKETS[market]
    sale=dict(scope='SYNTHETIC_SALE',market=market,currency=currency,engine=ctx['engine'],target_asin=ctx['target']['asin'],marketplace=marketplace,category='FIXTURE_CATEGORY',observed_at=ctx['observed_at'],gross_item='25',gross_shipping='0',vat_status='REGISTERED',output_vat_percent='23' if market=='IE' else '20')
    fee=dict(scope='SYNTHETIC_FEE',market=market,currency=currency,marketplace=marketplace,category=sale['category'],observed_at=ctx['observed_at'],effective_from='2026-11-01T00:00:00Z',effective_until='2026-12-01T00:00:00Z',basis='GROSS_ORDER',percent='15',minimum='0.30',fixed='0.30' if marketplace=='EBAY' else '0',fee_vat_percent='23' if market=='IE' else '20',fee_vat_recovery_percent='100')
    return sale,fee

def demo():
    r,c=fixtures(); q=logistics_fixture(c); s,f=financial_fixture(c); u,k=fixtures('UK','FBA_LAUNCH'); z=logistics_fixture(k); t,g=financial_fixture(k); es,ef=financial_fixture(c,'EBAY')
    cases={name:assess(rows,sale=sale,fee=fee,logistics=quotes,**ctx) for name,rows,ctx,quotes,sale,fee in [('irish_amazon',r,c,q,s,f),('uk_fba',u,k,z,t,g),('irish_ebay',r,c,q,es,ef),('missing_fee',r,c,q,s,None),('unknown_vat',r,c,q,dict(s,vat_status='UNKNOWN',output_vat_percent=None),f),('low_price',r,c,q,dict(s,gross_item='2'),f),('nonregistered',r,c,q,dict(s,vat_status='NOT_REGISTERED',output_vat_percent=None),dict(f,fee_vat_recovery_percent='0'))]}
    return dict(phase='3.4A',mode='SYNTHETIC_OFFLINE_ONLY',cases=cases,**SAFETY)

if __name__=='__main__': print(json.dumps(demo(),indent=2,allow_nan=False))
