"""Synthetic seller structure screening; no network or purchase operations."""
import json
from collections import Counter
from decimal import Decimal
from phase33a_competition import assess as snapshot, fixture, MARKETS
from phase31d_offers import money

def assess(rows, *, seller_units=None, **context):
    a=snapshot(rows, **context)
    listings=a['listings']; n=len(listings)
    counts=Counter(r['seller_ref'] for r in listings if r['seller_ref'] is not None)
    known=sum(counts.values()); complete=known==n and n>0
    shares={s:round(v/n*100,4) for s,v in sorted(counts.items())} if n else {}
    hhi=round(sum((v/n)**2 for v in counts.values())*10000,2) if complete else None
    top=round(max(counts.values())/n*100,2) if complete else None
    families={r['parent_asin'] or r['asin'] for r in listings}
    reasons=list(a['reasons']); hard=[]
    # Separate explicit seller-level fixture data, scoped to this exact snapshot.
    supplied={} if seller_units is None else seller_units
    if type(supplied) is not dict or set(supplied)-set(counts): raise ValueError('INVALID_SELLER_EVIDENCE')
    for s,record in supplied.items():
        if type(record) is not dict or set(record)!={'market','query','observed_at','scope','units'}: raise ValueError('INVALID_SELLER_EVIDENCE')
        if any(record[k]!=a[k] for k in ('market','query','observed_at')) or record['scope']!='SYNTHETIC_SELLER_NICHE_30_DAY': raise ValueError('SELLER_SCOPE_MISMATCH')
        if type(record['units']) is not int or not 0<=record['units']<=100000000: raise ValueError('INVALID_SELLER_UNITS')
    qualifying=sum(r['units']>=100 for r in supplied.values())
    floor=Decimal('20') if a['market']=='UK' and a['engine']=='FBA_LAUNCH' else None
    priced=sum(money(r['price'])>=floor for r in listings if r['price'] is not None) if floor is not None else None
    if a['status']!='SYNTHETIC_STRUCTURE_READY': reasons.append('UPSTREAM_REVIEW')
    if top is not None and (top>=50 or hhi>=2500): reasons.append('CONCENTRATED_LISTING_REPRESENTATION')
    if len(families)<n: reasons.append('EXPLICIT_VARIATION_GROUPS')
    if a['engine']=='FBA_LAUNCH':
        if len(supplied)!=len(counts): reasons.append('SELLER_LEVEL_EVIDENCE_INCOMPLETE')
        elif qualifying<5: hard.append('FEWER_THAN_FIVE_QUALIFYING_SELLERS')
        if floor is None: reasons.append('IRISH_PRICE_FLOOR_UNCALIBRATED')
        elif priced<5: hard.append('FEWER_THAN_FIVE_PRICE_QUALIFYING_LISTINGS')
    # Incomplete upstream evidence cannot support definitive negative conclusions.
    status='REVIEW_REQUIRED' if a['status']!='SYNTHETIC_STRUCTURE_READY' else 'SYNTHETIC_REJECT' if hard else 'REVIEW_REQUIRED' if reasons else 'SYNTHETIC_SCREENING_CANDIDATE'
    return dict(phase='3.3B',mode='SYNTHETIC_OFFLINE_ONLY',market=a['market'],engine=a['engine'],currency=a['currency'],selected_count=n,known_sellers=len(counts),unknown_seller_listings=n-known,listing_representation_pct=shares,listing_hhi=hhi,top_seller_listing_pct=top,explicit_family_count=len(families),fulfilment_counts=dict(Counter(r['fulfilment'] for r in listings)),seller_evidence_count=len(supplied),qualifying_seller_count=qualifying if supplied else None,price_floor=str(floor) if floor is not None else None,price_qualifying_count=priced,upstream_status=a['status'],reasons=reasons,hard_flags=hard,status=status,seller_sales_verified=False,market_share_verified=False,saturation_verified=False,live_authorized=False,purchases_enabled=False,network_requests=0,paid_calls=0,database_writes=0,verified_opportunities=0,production_ready=False)

def context(m='UK',e='FBA_LAUNCH'):
    return dict(market=m,domain=MARKETS[m][0],currency=MARKETS[m][1],engine=e,query='fixture product',observed_at='2026-11-29T06:00:00Z',as_of='2026-11-29T07:00:00Z')

def evidence(rows,c,units=120):
    return {r['seller_ref']:dict(market=c['market'],query=c['query'],observed_at=c['observed_at'],scope='SYNTHETIC_SELLER_NICHE_30_DAY',units=units) for r in rows if r['seller_ref'] is not None}

def demo():
    rows=[fixture(i) for i in range(1,16)]; c=context(); ie=context('IE'); res=context('IE','RESELLING')
    concentrated=[dict(r,seller_ref='FIX-S1') if i<10 else r for i,r in enumerate(rows)]
    cheap=[dict(r,price='10.00') for r in rows]
    cases={'distributed_uk':assess(rows,seller_units=evidence(rows,c),**c),'concentrated':assess(concentrated,seller_units=evidence(concentrated,c),**c),'listing_estimates_only':assess(rows,**c),'weak_seller_units':assess(rows,seller_units=evidence(rows,c,99),**c),'low_price':assess(cheap,seller_units=evidence(cheap,c),**c),'irish_uncalibrated':assess(rows,seller_units=evidence(rows,ie),**ie),'irish_reselling':assess(rows,**res),'missing_seller':assess([dict(rows[0],seller_ref=None)]+rows[1:],**res)}
    return dict(phase='3.3B',cases=cases,production_ready=False)
if __name__=='__main__': print(json.dumps(demo(),indent=2))
