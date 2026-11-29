"""Offline competition snapshot contract. No transport, storage or purchase actions."""
import json
import re
from collections import Counter
from datetime import timedelta
from phase31a_providers import MODES
from phase31c_marketplace import MARKETS, AVAILABILITY, route
from phase31d_offers import timestamp, money

TOP_N = 15
MAX_ROWS = 1000
FIELDS = set('position placement asin parent_asin brand seller_ref fulfilment amazon_retail private_label price availability review_count rating monthly_units units_kind'.split())

def token(value, pattern):
    if type(value) is not str or not re.fullmatch(pattern, value):
        raise ValueError('INVALID_IDENTIFIER')
    return value

def normalize(row):
    if type(row) is not dict or set(row) != FIELDS:
        raise ValueError('INVALID_ROW')
    r = dict(row)
    if type(r['position']) is not int or not 1 <= r['position'] <= MAX_ROWS:
        raise ValueError('INVALID_POSITION')
    for key, allowed in [('placement', ('ORGANIC','SPONSORED','UNKNOWN')), ('fulfilment', ('FBA','FBM','UNKNOWN')), ('availability', AVAILABILITY), ('units_kind', ('ESTIMATE','UNKNOWN'))]:
        if r[key] not in allowed:
            raise ValueError('INVALID_'+key.upper())
    token(r['asin'], r'[A-Z0-9]{10}')
    if r['parent_asin'] is not None:
        token(r['parent_asin'], r'[A-Z0-9]{10}')
        if r['parent_asin']==r['asin']: raise ValueError('SELF_PARENT')
    if r['seller_ref'] is not None:
        token(r['seller_ref'], r'FIX-[A-Z0-9]{1,24}')
    if r['brand'] is not None:
        token(r['brand'], r'[A-Za-z0-9][A-Za-z0-9 .&-]{0,79}')
        r['brand']=' '.join(r['brand'].casefold().split())
    for k in ('amazon_retail','private_label'):
        if r[k] is not None and type(r[k]) is not bool: raise ValueError('INVALID_FLAG')
    if r['amazon_retail'] is True and r['private_label'] is True:
        raise ValueError('AMBIGUOUS_RETAIL_CLASSIFICATION')
    for k in ('review_count','monthly_units'):
        if r[k] is not None and (type(r[k]) is not int or not 0 <= r[k] <= 100000000): raise ValueError('INVALID_COUNT')
    if (r['monthly_units'] is None) != (r['units_kind']=='UNKNOWN'): raise ValueError('INVALID_UNITS_PROVENANCE')
    if r['price'] is not None and money(r['price'])<=0: raise ValueError('INVALID_PRICE')
    if r['rating'] is not None and not 1 <= money(r['rating']) <= 5: raise ValueError('INVALID_RATING')
    return r

def assess(rows, *, market, domain, currency, engine, query, observed_at, as_of, provider='synthetic'):
    if provider!='synthetic' or engine not in MODES: raise ValueError('OFFLINE_ONLY')
    if market not in MARKETS or MARKETS[market]!=(domain,currency): raise ValueError('MARKET_CONTEXT_MISMATCH')
    if not route(provider,market,'discovery',engine)['route_allowed']: raise ValueError('PROVIDER_BLOCKED')
    token(query,r'[A-Za-z0-9][A-Za-z0-9 -]{0,119}')
    now, observed=timestamp(as_of),timestamp(observed_at)
    if observed>now: raise ValueError('FUTURE_OBSERVATION')
    if type(rows) is not list or len(rows)>MAX_ROWS: raise ValueError('INVALID_BATCH')
    invalid=Counter(); bypos={}; duplicates=0; conflicts=set()
    for raw in rows:
        try: r=normalize(raw)
        except (ValueError,TypeError) as e:
            invalid[str(e) if isinstance(e,ValueError) else 'INVALID_TYPE']+=1; continue
        p=r['position']
        if p in bypos:
            if bypos[p]==r: duplicates+=1
            else: conflicts.add(p)
        else: bypos[p]=r
    organic=[]; seen={}; repeated=0; asin_conflicts=set(); sponsored=0; unknown=0
    for p,r in sorted(bypos.items()):
        if p in conflicts: continue
        if r['placement']=='SPONSORED': sponsored+=1; continue
        if r['placement']=='UNKNOWN': unknown+=1; continue
        a=r['asin']
        if a in seen:
            repeated+=1
            if {k:v for k,v in r.items() if k!='position'}!={k:v for k,v in seen[a].items() if k!='position'}: asin_conflicts.add(a)
            continue
        seen[a]=r; organic.append(r)
    # Never backfill quarantined entries and present them as a complete top 15.
    selected=organic[:TOP_N]
    selected=[r for r in selected if r['asin'] not in asin_conflicts]
    missing={k:sum(r[k] is None or r[k]=='UNKNOWN' for r in selected) for k in ('brand','seller_ref','fulfilment','amazon_retail','private_label','price','availability','review_count','rating','monthly_units')}
    reasons=[]
    if now-observed>timedelta(hours=24): reasons.append('STALE_SNAPSHOT')
    if invalid or conflicts or asin_conflicts: reasons.append('INVALID_OR_CONFLICTING_EVIDENCE')
    if unknown: reasons.append('UNKNOWN_PLACEMENT')
    if sorted(bypos)!=list(range(1,max(bypos,default=0)+1)): reasons.append('POSITION_GAPS')
    if len(selected)<TOP_N: reasons.append('INSUFFICIENT_ORGANIC_LISTINGS')
    if any(missing.values()): reasons.append('MISSING_COMPETITION_FIELDS')
    # Parent links are explicit only; unknown parent never implies confirmed independence.
    return dict(phase='3.3A',mode='SYNTHETIC_OFFLINE_ONLY',market=market,domain=domain,currency=currency,engine=engine,query=query,observed_at=observed_at,as_of=as_of,top_n=TOP_N,input_count=len(rows),duplicate_rows=duplicates,repeated_organic_asins=repeated,sponsored_positions=sponsored,unknown_positions=unknown,invalid=dict(invalid),conflicting_positions=sorted(conflicts),conflicting_asins=sorted(asin_conflicts),selected_count=len(selected),listings=selected,explicit_parent_groups=dict(Counter(r['parent_asin'] for r in selected if r['parent_asin'] is not None)),known_unique_seller_refs=len({r['seller_ref'] for r in selected if r['seller_ref'] is not None}),missing=missing,reasons=reasons,status='REVIEW_REQUIRED' if reasons else 'SYNTHETIC_STRUCTURE_READY',provider_origin_authenticated=False,competition_verified=False,monthly_sales_verified=False,live_authorized=False,purchases_enabled=False,network_requests=0,paid_calls=0,database_writes=0,verified_opportunities=0)

def fixture(i, **changes):
    r=dict(position=i,placement='ORGANIC',asin=f'B{i:09d}',parent_asin=None,brand='Fixture Brand',seller_ref=f'FIX-S{i}',fulfilment='FBA',amazon_retail=False,private_label=True,price='22.00',availability='IN_STOCK',review_count=50,rating='4.2',monthly_units=120,units_kind='ESTIMATE')
    r.update(changes); return r

def demo():
    base=[fixture(i) for i in range(1,19)]
    mixed=[fixture(1,placement='SPONSORED')]+[fixture(i) for i in range(2,19)]
    mixed[4]=dict(mixed[3],position=5)
    cases=[('complete_uk','UK','FBA_LAUNCH',base,'2026-11-29T06:00:00Z'),('mixed_ie','IE','RESELLING',mixed,'2026-11-29T06:00:00Z'),('missing','UK','RESELLING',[dict(r,seller_ref=None) if r['position']==1 else r for r in base],'2026-11-29T06:00:00Z'),('sparse','IE','FBA_LAUNCH',base[:8],'2026-11-29T06:00:00Z'),('stale','UK','FBA_LAUNCH',base,'2026-11-27T06:00:00Z'),('conflict','IE','RESELLING',base+[dict(base[0],price='30.00')],'2026-11-29T06:00:00Z')]
    return {'phase':'3.3A','cases':{name:assess(rows,market=m,domain=MARKETS[m][0],currency=MARKETS[m][1],engine=e,query='fixture product',observed_at=t,as_of='2026-11-29T07:00:00Z') for name,m,e,rows,t in cases},'production_ready':False}

if __name__=='__main__': print(json.dumps(demo(),indent=2))
