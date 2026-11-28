"""Synthetic-only Amazon offer evidence; no transport, persistence or purchase actions."""
import json
import re
from collections import Counter, defaultdict
from datetime import datetime, timezone, timedelta
from decimal import Decimal
from statistics import median
from phase31b_catalogue import normalize_row, identify, MAX_ROWS
from phase31c_marketplace import MARKETS, AVAILABILITY, route
from phase31a_providers import MODES

FIELDS = frozenset('catalogue domain currency availability offer_ref seller_ref condition fulfilment featured item_price shipping observed_at'.split())
MAX_AGE = timedelta(hours=24)

def money(value):
    if type(value) is not str or not re.fullmatch(r'[0-9]{1,7}(?:\.[0-9]{1,2})?', value):
        raise ValueError('INVALID_PRICE')
    return Decimal(value)

def timestamp(value):
    if type(value) is not str or not re.fullmatch(r'\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z', value):
        raise ValueError('INVALID_TIMESTAMP')
    try:
        return datetime.strptime(value, '%Y-%m-%dT%H:%M:%SZ').replace(tzinfo=timezone.utc)
    except ValueError:
        raise ValueError('INVALID_TIMESTAMP') from None

def normalize_offer(row, now):
    if type(row) is not dict or set(row) != FIELDS:
        raise ValueError('INVALID_ENVELOPE')
    try:
        cat = normalize_row(row['catalogue'])
    except (ValueError, TypeError):
        raise ValueError('INVALID_CATALOGUE') from None
    if not cat['asin']:
        raise ValueError('MISSING_ASIN')
    market = cat['marketplace']
    if (row['domain'], row['currency']) != MARKETS[market]:
        raise ValueError('MARKET_CONTEXT_MISMATCH')
    for key, allowed in [('availability', AVAILABILITY), ('condition', ('NEW','USED','UNKNOWN')), ('fulfilment', ('FBA','FBM','UNKNOWN'))]:
        if type(row[key]) is not str or row[key] not in allowed:
            raise ValueError('INVALID_'+key.upper())
    for key in ('offer_ref','seller_ref'):
        if type(row[key]) is not str or not re.fullmatch(r'FIX-[A-Z0-9]{1,24}',row[key]):
            raise ValueError('INVALID_FIXTURE_REFERENCE')
    if row['featured'] is not None and type(row['featured']) is not bool:
        raise ValueError('INVALID_FEATURED')
    observed = timestamp(row['observed_at'])
    if observed > now:
        raise ValueError('FUTURE_OBSERVATION')
    item = money(row['item_price'])
    if item <= 0:
        raise ValueError('INVALID_PRICE')
    shipping = None if row['shipping'] is None else money(row['shipping'])
    return dict(cat=cat, original=row['catalogue'], market=market, currency=row['currency'], offer=row['offer_ref'], seller=row['seller_ref'], availability=row['availability'], condition=row['condition'], fulfilment=row['fulfilment'], featured=row['featured'], item=item, shipping=shipping, observed=observed)

def fmt(value):
    return format(value, 'f')

def process(rows, *, as_of, provider='synthetic', engine='RESELLING'):
    if provider != 'synthetic' or engine not in MODES:
        raise ValueError('OFFLINE_ONLY')
    now = timestamp(as_of)
    if type(rows) is not list or len(rows)>MAX_ROWS:
        raise ValueError('INVALID_BATCH')
    for market in MARKETS:
        if not route(provider, market, 'offers', engine)['route_allowed']:
            raise ValueError('PROVIDER_BLOCKED')
    invalid=Counter(); excluded=Counter(); duplicates=0; buckets=defaultdict(list); seen=set()
    for row in rows:
        try:
            r=normalize_offer(row, now)
        except (ValueError, TypeError) as e:
            invalid[str(e) if isinstance(e, ValueError) else 'INVALID_ENVELOPE']+=1
            continue
        key=(tuple(r['cat'].values()),r['offer'],r['seller'],r['availability'],r['condition'],r['fulfilment'],r['featured'],r['item'],r['shipping'],r['observed'])
        if key in seen:
            duplicates+=1; continue
        seen.add(key)
        buckets[(r['market'],r['cat']['asin'])].append(r)
    # Detect catalogue conflicts across all ASINs in each market, including GTIN collisions.
    unique_cats={tuple(r['cat'].values()):r['original'] for group in buckets.values() for r in group}
    decisions=identify(list(unique_cats.values()),provider=provider,engine=engine)['results']
    cat_status={key:result['status'] for key,result in zip(unique_cats,decisions)}
    groups=[]
    for (market,asin), group in sorted(buckets.items()):
        by_offer=defaultdict(list)
        for r in group: by_offer[r['offer']].append(r)
        eligible=[]; reasons=Counter()
        for snapshots in by_offer.values():
            latest=max(r['observed'] for r in snapshots)
            newest=[r for r in snapshots if r['observed']==latest]
            reasons['SUPERSEDED']+=len(snapshots)-len(newest)
            if len(newest)!=1 or len({r['seller'] for r in snapshots})!=1:
                reasons['OFFER_CONFLICT']+=len(newest); continue
            r=newest[0]
            if cat_status[tuple(r['cat'].values())]!='STRUCTURED_CATALOGUE_CANDIDATE': reason='CATALOGUE_NOT_CANDIDATE'
            elif now-r['observed']>MAX_AGE: reason='STALE'
            elif r['availability']!='IN_STOCK': reason='NOT_IN_STOCK'
            elif r['condition']!='NEW': reason='CONDITION_NOT_NEW'
            elif r['shipping'] is None: reason='SHIPPING_UNKNOWN'
            elif r['fulfilment']=='UNKNOWN': reason='FULFILMENT_UNKNOWN'
            else:
                eligible.append((r,r['item']+r['shipping'])); continue
            reasons[reason]+=1
        # Conservative heuristic only: flag extreme values relative to median when >= 3 offers.
        baseline=median([p for _,p in eligible]) if len(eligible)>=3 else None
        comparable=[]
        for r,p in eligible:
            if baseline is not None and (p<baseline/2 or p>baseline*2): reasons['PRICE_ANOMALY']+=1
            else: comparable.append((r,p))
        prices=[p for _,p in comparable]
        featured=[p for r,p in comparable if r['featured'] is True]
        featured_status='SINGLE_REPORTED' if len(featured)==1 and sum(r['featured'] is True for r,_ in eligible)==1 else 'CONFLICT' if sum(r['featured'] is True for r,_ in eligible)>1 else 'UNKNOWN'
        excluded.update(reasons)
        groups.append(dict(market=market,currency=MARKETS[market][1],fixture_group=len(groups)+1,unique_observations=len(group),comparable_offers=len(prices),distinct_fixture_sellers=len({r['seller'] for r,_ in comparable}),fulfilment_counts=dict(Counter(r['fulfilment'] for r,_ in comparable)),minimum=fmt(min(prices)) if prices else None,median=fmt(median(prices)) if prices else None,maximum=fmt(max(prices)) if prices else None,featured_status=featured_status,featured_delivered_price=fmt(featured[0]) if featured_status=='SINGLE_REPORTED' else None,excluded={k:v for k,v in reasons.items() if v},price_verified=False,identity_verified=False))
    return dict(phase='3.1D',mode='SYNTHETIC_OFFLINE_ONLY',status='COMPLETE',engine=engine,as_of=as_of,input_count=len(rows),invalid_count=sum(invalid.values()),invalid_reasons=dict(invalid),duplicates_removed=duplicates,comparable_offers=sum(g['comparable_offers'] for g in groups),excluded_count=sum(excluded.values()),excluded_reasons={k:v for k,v in excluded.items() if v},groups=groups,network_requests=0,paid_calls=0,database_writes=0,live_authorized=False,purchases_enabled=False,verified_opportunities=0,profitability_verified=False,demand_verified=False)

def fixture(**changes):
    base=dict(catalogue=dict(marketplace='UK',asin='B000TEST01',gtin='4006381333931',brand='Fixture',model='X1',variant='Blue',pack_count=1),domain='amazon.co.uk',currency='GBP',availability='IN_STOCK',offer_ref='FIX-A',seller_ref='FIX-S1',condition='NEW',fulfilment='FBA',featured=True,item_price='20.00',shipping='0.00',observed_at='2026-11-28T10:00:00Z')
    return dict(base,**changes)

AS_OF='2026-11-28T12:00:00Z'
def demo():
    a=fixture(); b=fixture(offer_ref='FIX-B',seller_ref='FIX-S2',fulfilment='FBM',featured=False,item_price='19.00',shipping='3.00'); c=fixture(offer_ref='FIX-C',seller_ref='FIX-S3',featured=False,item_price='100.00'); d=fixture(offer_ref='FIX-D',featured=False,shipping=None); e=fixture(offer_ref='FIX-E',featured=False,observed_at='2026-11-26T10:00:00Z'); f=fixture(offer_ref='FIX-F',featured=False,availability='OUT_OF_STOCK'); g=fixture(catalogue=dict(a['catalogue'],marketplace='IE'),domain='amazon.ie',currency='EUR',item_price='24.00'); h=fixture(currency='EUR')
    return process([a,a,b,c,d,e,f,g,h],as_of=AS_OF)

if __name__=='__main__':
    print(json.dumps(demo(),indent=2))
