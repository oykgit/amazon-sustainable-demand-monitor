"""Offline supplier discovery contract; no transport, orders or persistence."""
import json
from decimal import Decimal
from collections import Counter
from datetime import timedelta
from phase33d_reviews import assess as reviews, annotations, visual_fixture
from phase33c_brands import base, brand_fixture
from phase33b_sellers import context, evidence
from phase33a_competition import assess as snapshot, token
from phase3d_matching import gtin, normalized
from phase31d_offers import timestamp, money

KINDS=('RETAIL','WHOLESALE','MANUFACTURER','MARKETPLACE')
ATTRS=('brand','model','variant','pack_count','gtin')

def identity(r):
    if type(r) is not dict or set(r)!=set(ATTRS): raise ValueError('INVALID_IDENTITY')
    out={k:normalized(r[k]) for k in ATTRS[:3]}
    if any(r[k] is not None and not out[k] for k in ATTRS[:3]): raise ValueError('INVALID_ATTRIBUTE')
    p=r['pack_count']
    if p is not None and (type(p) is not int or not 1<=p<=10000): raise ValueError('INVALID_PACK')
    return dict(out,pack_count=p,gtin=gtin(r['gtin']))

def assess(rows, *, target, offers, brand_evidence=None, seller_units=None, complaints=None, visual=None, **ctx):
    upstream=reviews(rows,brand_evidence=brand_evidence,seller_units=seller_units,complaints=complaints,visual=visual,**ctx)
    a=snapshot(rows,**ctx); market=a['market']; currency=a['currency']; engine=a['engine']
    if type(target) is not dict or set(target)!={'asin','identity'}: raise ValueError('INVALID_TARGET')
    listing=next((r for r in a['listings'] if r['asin']==target['asin']),None)
    if listing is None: raise ValueError('TARGET_NOT_SELECTED')
    ident=identity(target['identity'])
    if ident['brand']!=listing['brand']: raise ValueError('TARGET_BRAND_MISMATCH')
    if type(offers) is not list or len(offers)>1000: raise ValueError('INVALID_BATCH')
    # No live provider is permitted. A plan is an offline description, not a request.
    plans=[dict(kind=k,market=market,query=a['query'],status='OFFLINE_FIXTURE_ONLY') for k in KINDS]
    seen={}; conflicts=set(); duplicates=0
    fields=set('supplier_ref offer_ref kind market currency scope observed_at identity price moq condition availability'.split())
    for r in offers:
        if type(r) is not dict or set(r)!=fields: raise ValueError('INVALID_OFFER')
        token(r['supplier_ref'],r'FIX-[A-Z0-9]{1,24}'); token(r['offer_ref'],r'FIX-[A-Z0-9]{1,24}')
        if r['scope']!='SYNTHETIC_SUPPLIER_OFFER' or r['market']!=market or r['currency']!=currency or r['kind'] not in KINDS: raise ValueError('OFFER_SCOPE_MISMATCH')
        if timestamp(r['observed_at'])>timestamp(a['as_of']): raise ValueError('FUTURE_OFFER')
        if r['moq'] is not None and (type(r['moq']) is not int or not 1<=r['moq']<=1000000): raise ValueError('INVALID_MOQ')
        if r['condition'] not in ('NEW','USED','REFURBISHED','UNKNOWN') or r['availability'] not in ('IN_STOCK','OUT_OF_STOCK','UNKNOWN'): raise ValueError('INVALID_OFFER_STATE')
        p=money(r['price']) if r['price'] is not None else None
        if p is not None and p<=0: raise ValueError('INVALID_PRICE')
        nr=dict(r,identity=identity(r['identity']),price=p)
        key=(r['supplier_ref'],r['offer_ref'])
        if key in seen:
            if seen[key]==nr: duplicates+=1
            else: conflicts.add(key)
        else: seen[key]=nr
    results=[]
    for key,r in sorted(seen.items()):
        reasons=[]; hard=[]
        if key in conflicts: reasons.append('CONFLICTING_OFFER')
        if timestamp(a['as_of'])-timestamp(r['observed_at'])>timedelta(hours=24): reasons.append('STALE_OFFER')
        for k in ATTRS:
            x,y=ident[k],r['identity'][k]
            if x is None or y is None: reasons.append(k.upper()+'_UNKNOWN')
            elif x!=y: hard.append(k.upper()+'_CONFLICT')
        if r['condition']=='UNKNOWN': reasons.append('CONDITION_UNKNOWN')
        elif r['condition']!='NEW': hard.append('NON_NEW')
        if r['availability']!='IN_STOCK': reasons.append('AVAILABILITY_'+r['availability'])
        if r['price'] is None: reasons.append('PRICE_UNKNOWN')
        if r['moq'] is None: reasons.append('MOQ_UNKNOWN')
        if upstream['status']=='SYNTHETIC_REJECT': hard.append('UPSTREAM_REJECT')
        elif upstream['status']!='SYNTHETIC_SCREENING_CANDIDATE': reasons.append('UPSTREAM_REVIEW')
        # Exact identity is appropriate for resale, never evidence of a feasible new private-label design.
        if engine=='FBA_LAUNCH': reasons.append('NEW_PRODUCT_SPECIFICATION_NOT_ASSESSED')
        status='SYNTHETIC_REJECT' if hard else 'REVIEW_REQUIRED' if reasons else 'SYNTHETIC_SOURCING_CANDIDATE'
        cost=r['price']*r['moq'] if r['price'] is not None and r['moq'] is not None else None
        results.append(dict(supplier_ref=key[0],offer_ref=key[1],kind=r['kind'],status=status,reasons=reasons,hard_flags=hard,price_per_saleable_pack=str(r['price']) if r['price'] is not None else None,moq_packs=r['moq'],minimum_stock_cost=str(cost) if cost is not None else None,currency=currency))
    order={'SYNTHETIC_SOURCING_CANDIDATE':0,'REVIEW_REQUIRED':1,'SYNTHETIC_REJECT':2}
    results.sort(key=lambda r:(order[r['status']],Decimal(r['minimum_stock_cost']) if r['minimum_stock_cost'] is not None else Decimal('Infinity'),r['supplier_ref'],r['offer_ref']))
    return dict(phase='3.3E',mode='SYNTHETIC_OFFLINE_ONLY',market=market,engine=engine,currency=currency,target_asin=target['asin'],upstream_status=upstream['status'],discovery_plans=plans,input_count=len(offers),duplicate_offers=duplicates,conflicting_offers=len(conflicts),unique_supplier_refs=len({r['supplier_ref'] for r in results}),decision_counts=dict(Counter(r['status'] for r in results)),offers=results,identity_verified=False,supplier_verified=False,landed_cost_verified=False,profitability_verified=False,live_authorized=False,purchases_enabled=False,network_requests=0,paid_calls=0,database_writes=0,verified_opportunities=0,production_ready=False)

def fixtures(market='IE',engine='RESELLING'):
    c=context(market,engine); rows=base(); ident=dict(brand=rows[0]['brand'],model='X1',variant='Blue',pack_count=2,gtin='4006381333931')
    target=dict(asin=rows[0]['asin'],identity=ident)
    def offer(i,kind,price,moq,**kw):
        r=dict(supplier_ref=f'FIX-SUP{i}',offer_ref=f'FIX-O{i}',kind=kind,market=market,currency=c['currency'],scope='SYNTHETIC_SUPPLIER_OFFER',observed_at=c['observed_at'],identity=dict(ident),price=price,moq=moq,condition='NEW',availability='IN_STOCK'); r.update(kw); return r
    offers=[offer(1,'RETAIL','6.50',10),offer(2,'WHOLESALE','4.00',50),offer(3,'WHOLESALE','3.20',100),offer(4,'MANUFACTURER','2.00',500),offer(5,'MARKETPLACE','1.00',10,identity=dict(ident,pack_count=1)),offer(6,'WHOLESALE','3.00',None)]
    return rows,dict(target=target,offers=offers,brand_evidence=brand_fixture(rows,c),seller_units=evidence(rows,c,120),complaints=annotations(rows,c),visual=visual_fixture(rows,c),**c)

def demo():
    r,c=fixtures(); u,k=fixtures('UK','FBA_LAUNCH')
    return dict(phase='3.3E',cases={'irish_reselling':assess(r,**c),'uk_fba':assess(u,**k),'duplicate':assess(r,**dict(c,offers=c['offers']+[c['offers'][0]]))},production_ready=False)
if __name__=='__main__': print(json.dumps(demo(),indent=2))
