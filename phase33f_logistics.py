"""Synthetic sourcing-cost and reliability screening. No external I/O."""
import json
from decimal import Decimal, ROUND_CEILING
from datetime import timedelta
from collections import Counter
from phase33e_suppliers import assess as sourcing, fixtures
from phase31d_offers import money, timestamp

COSTS=('freight','duty','preparation','other','vat_cash','vat_recoverable')
CHECKS=('business_identity','trading_documents','product_compliance','delivery_evidence')
FIELDS=set(('supplier_ref','offer_ref','market','currency','target_asin','scope','observed_at','moq_packs','price_per_saleable_pack','lead_days','weight_g','length_mm','width_mm','height_mm','fx_eur_per_currency','fx_observed_at')+COSTS+CHECKS)

def integer(v,maximum):
    if v is not None and (type(v) is not int or not 1<=v<=maximum): raise ValueError('INVALID_INTEGER')
    return v

def fx(v):
    if v is None: return None
    import re
    if type(v) is not str or not re.fullmatch(r'[0-9]{1,3}(?:\.[0-9]{1,6})?',v) or not 0<Decimal(v)<=100: raise ValueError('INVALID_FX')
    return Decimal(v)

def eur(v): return str(v.quantize(Decimal('.01'),rounding=ROUND_CEILING))

def assess(rows, *, logistics, budget_eur='750', reserve_percent=20, **ctx):
    a=sourcing(rows,**ctx); now=timestamp(ctx['as_of']); budget=money(budget_eur)
    if not 500<=budget<=1000 or type(reserve_percent) is not int or not 0<=reserve_percent<=50: raise ValueError('INVALID_BUDGET')
    usable=budget*(100-reserve_percent)/100
    if type(logistics) is not list or len(logistics)>1000: raise ValueError('INVALID_BATCH')
    known={(r['supplier_ref'],r['offer_ref']):r for r in a['offers']}; seen={}; conflicts=set(); duplicates=0
    for r in logistics:
        if type(r) is not dict or set(r)!=FIELDS: raise ValueError('INVALID_LOGISTICS')
        key=(r['supplier_ref'],r['offer_ref'])
        if key not in known or (r['market'],r['currency'],r['target_asin'],r['scope'])!=(a['market'],a['currency'],a['target_asin'],'SYNTHETIC_LOGISTICS'): raise ValueError('SCOPE_MISMATCH')
        o=known[key]
        if r['moq_packs']!=o['moq_packs'] or type(r['moq_packs']) is not type(o['moq_packs']) or r['price_per_saleable_pack']!=o['price_per_saleable_pack']: raise ValueError('QUOTE_MISMATCH')
        if timestamp(r['observed_at'])>now: raise ValueError('FUTURE_QUOTE')
        for k in COSTS:
            if r[k] is not None: money(r[k])
        if r['vat_cash'] is not None and r['vat_recoverable'] is not None and money(r['vat_recoverable'])>money(r['vat_cash']): raise ValueError('INVALID_VAT')
        for k in CHECKS:
            if r[k] not in ('PASS','FAIL','UNKNOWN'): raise ValueError('INVALID_CHECK')
        for k in ('lead_days','weight_g','length_mm','width_mm','height_mm'): integer(r[k],1000000)
        rate=fx(r['fx_eur_per_currency'])
        if a['currency']=='EUR' and rate!=1: raise ValueError('EUR_RATE_MUST_BE_ONE')
        if r['fx_observed_at'] is not None and timestamp(r['fx_observed_at'])>now: raise ValueError('FUTURE_FX')
        if key in seen:
            if seen[key]==r: duplicates+=1
            else: conflicts.add(key)
        else: seen[key]=r
    out=[]
    for key,o in known.items():
        r=seen.get(key); reasons=[]; hard=[]; cash=net=unit=cash_eur=None; parcel='UNKNOWN'
        if o['status']=='SYNTHETIC_REJECT': hard.append('UPSTREAM_REJECT')
        elif o['status']!='SYNTHETIC_SOURCING_CANDIDATE': reasons.append('UPSTREAM_REVIEW')
        if key in conflicts: reasons.append('CONFLICTING_LOGISTICS'); r=None
        if r is None: reasons.append('LOGISTICS_MISSING')
        else:
            stale=now-timestamp(r['observed_at'])>timedelta(hours=24)
            if stale: reasons.append('STALE_LOGISTICS')
            for k in CHECKS:
                if r[k]=='FAIL': hard.append(k.upper()+'_FAIL')
                elif r[k]=='UNKNOWN': reasons.append(k.upper()+'_UNKNOWN')
            if r['lead_days'] is None: reasons.append('LEAD_TIME_UNKNOWN')
            elif r['lead_days']>30: reasons.append('LONG_LEAD_TIME')
            dims=[r[k] for k in ('length_mm','width_mm','height_mm')]
            if None in dims or r['weight_g'] is None: reasons.append('PARCEL_UNKNOWN')
            else:
                # Internal illustrative envelope, NOT a carrier or Amazon fee classification.
                parcel='WITHIN_PROVISIONAL_ENVELOPE' if all(x<=y for x,y in zip(sorted(dims),[260,340,450])) and r['weight_g']<=12000 else 'OUTSIDE_PROVISIONAL_ENVELOPE'
                if parcel.startswith('OUTSIDE'): (hard if a['engine']=='FBA_LAUNCH' else reasons).append('PARCEL_OUTSIDE_ENVELOPE')
            if any(r[k] is None for k in COSTS) or o['minimum_stock_cost'] is None: reasons.append('COST_INCOMPLETE')
            elif not stale:
                cash=Decimal(o['minimum_stock_cost'])+sum(money(r[k]) for k in COSTS if k!='vat_recoverable')
                net=cash-money(r['vat_recoverable']); unit=net/Decimal(o['moq_packs'])
                rate=fx(r['fx_eur_per_currency'])
                if rate is None or r['fx_observed_at'] is None or now-timestamp(r['fx_observed_at'])>timedelta(hours=24): reasons.append('FX_MISSING_OR_STALE')
                else:
                    cash_eur=cash*rate
                    if cash_eur>usable: hard.append('BUDGET_EXCEEDED')
        status='SYNTHETIC_REJECT' if hard else 'REVIEW_REQUIRED' if reasons else 'SYNTHETIC_LOGISTICS_CANDIDATE'
        out.append(dict(supplier_ref=key[0],offer_ref=key[1],status=status,reasons=reasons,hard_flags=hard,currency=a['currency'],cash_total=str(cash) if cash is not None else None,net_landed_total=str(net) if net is not None else None,net_landed_per_pack=eur(unit) if unit is not None else None,cash_required_eur=eur(cash_eur) if cash_eur is not None else None,parcel_screen=parcel))
    return dict(phase='3.3F',mode='SYNTHETIC_OFFLINE_ONLY',market=a['market'],engine=a['engine'],budget_eur=eur(budget),available_eur=eur(usable),reserve_percent=reserve_percent,offers=out,duplicate_quotes=duplicates,conflicting_quotes=len(conflicts),decision_counts=dict(Counter(r['status'] for r in out)),supplier_verified=False,landed_cost_verified=False,fx_verified=False,tax_verified=False,parcel_class_verified=False,profitability_verified=False,network_requests=0,paid_calls=0,database_writes=0,verified_opportunities=0,live_authorized=False,purchases_enabled=False,production_ready=False)

def logistics_fixture(ctx):
    return [dict(supplier_ref=o['supplier_ref'],offer_ref=o['offer_ref'],market=o['market'],currency=o['currency'],target_asin=ctx['target']['asin'],scope='SYNTHETIC_LOGISTICS',observed_at=ctx['observed_at'],moq_packs=o['moq'],price_per_saleable_pack=o['price'],lead_days=7,weight_g=400,length_mm=200,width_mm=150,height_mm=100,fx_eur_per_currency='1' if o['currency']=='EUR' else '1.20',fx_observed_at=ctx['observed_at'],freight='20',duty='0',preparation='5',other='0',vat_cash='15',vat_recoverable='15',**{k:'PASS' for k in CHECKS}) for o in ctx['offers']]

def demo():
    rows,c=fixtures(); q=logistics_fixture(c); u,k=fixtures('UK','FBA_LAUNCH'); z=logistics_fixture(k)
    return dict(phase='3.3F',cases={'irish':assess(rows,logistics=q,**c),'uk_fba':assess(u,logistics=z,**k),'missing_cost':assess(rows,logistics=[dict(q[0],freight=None)]+q[1:],**c),'supplier_failure':assess(rows,logistics=[dict(q[0],business_identity='FAIL')]+q[1:],**c)},production_ready=False)
if __name__=='__main__': print(json.dumps(demo(),indent=2))
