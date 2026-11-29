"""Offline brand screening; explicit synthetic ownership evidence only."""
import json
from collections import Counter
from phase33a_competition import assess as snapshot, fixture, token
from phase33b_sellers import assess as sellers, context, evidence


def assess(rows, *, brand_evidence=None, seller_units=None, **ctx):
    a=snapshot(rows, **ctx)
    b=sellers(rows, seller_units=seller_units, **ctx)
    listings=a['listings']; n=len(listings)
    brands={r['brand'] for r in listings if r['brand'] is not None}
    supplied={} if brand_evidence is None else brand_evidence
    if type(supplied) is not dict or set(supplied)-brands:
        raise ValueError('INVALID_BRAND_EVIDENCE')
    owner_major={}
    for name, rec in supplied.items():
        if type(rec) is not dict or set(rec)!={'market','query','observed_at','scope','owner','major'}:
            raise ValueError('INVALID_BRAND_EVIDENCE')
        if any(rec[k]!=a[k] for k in ('market','query','observed_at')) or rec['scope']!='SYNTHETIC_BRAND_OWNERSHIP':
            raise ValueError('BRAND_SCOPE_MISMATCH')
        token(rec['owner'],r'FIX-[A-Z0-9]{1,24}')
        if type(rec['major']) is not bool: raise ValueError('INVALID_MAJOR_FLAG')
        if rec['owner'] in owner_major and owner_major[rec['owner']]!=rec['major']:
            raise ValueError('CONFLICTING_OWNER_CLASSIFICATION')
        owner_major[rec['owner']]=rec['major']
    counts=Counter(r['brand'] for r in listings if r['brand'] is not None)
    owners=Counter(supplied[r['brand']]['owner'] for r in listings if r['brand'] in supplied)
    complete=n==15 and sum(owners.values())==n and all(r['amazon_retail'] is not None and r['private_label'] is not None and r['fulfilment']!='UNKNOWN' for r in listings)
    major=sum(r['brand'] in supplied and supplied[r['brand']]['major'] for r in listings)
    retail=sum(r['amazon_retail'] is True for r in listings)
    union=sum(r['amazon_retail'] is True or (r['brand'] in supplied and supplied[r['brand']]['major']) for r in listings)
    private=sum(r['private_label'] is True and r['fulfilment']=='FBA' for r in listings)
    overlap=sum(r['private_label'] is True and r['fulfilment']=='FBA' and r['brand'] in supplied and supplied[r['brand']]['major'] for r in listings)
    def hhi(c): return round(sum((v/n)**2 for v in c.values())*10000,2) if n==15 and sum(c.values())==n else None
    owner_hhi=hhi(owners); owner_top=round(max(owners.values())/n*100,2) if owner_hhi is not None else None
    reasons=list(b['reasons']); hard=list(b['hard_flags'])
    if not complete: reasons.append('BRAND_EVIDENCE_INCOMPLETE')
    if owner_hhi is not None and (owner_hhi>=2500 or owner_top>=50): reasons.append('CONCENTRATED_OWNER_REPRESENTATION')
    if a['engine']=='FBA_LAUNCH' and complete and a['status']=='SYNTHETIC_STRUCTURE_READY':
        if union>5: hard.append('MORE_THAN_FIVE_MAJOR_OR_AMAZON_LISTINGS')
        if private<8: hard.append('PRIVATE_LABEL_FBA_NOT_MAJORITY')
    if a['engine']=='RESELLING' and retail: reasons.append('AMAZON_RETAIL_PRESENT')
    status=('SYNTHETIC_REJECT' if b['status']=='SYNTHETIC_REJECT' or (hard and a['status']=='SYNTHETIC_STRUCTURE_READY') else 'REVIEW_REQUIRED' if b['status']!='SYNTHETIC_SCREENING_CANDIDATE' or reasons else 'SYNTHETIC_SCREENING_CANDIDATE')
    return dict(phase='3.3C',mode='SYNTHETIC_OFFLINE_ONLY',market=a['market'],engine=a['engine'],currency=a['currency'],selected_count=n,brand_counts=dict(counts),owner_counts=dict(owners),brand_hhi=hhi(counts),owner_hhi=owner_hhi,top_owner_listing_pct=owner_top,brand_evidence_complete=complete,major_brand_count=major,amazon_retail_count=retail,major_or_amazon_count=union,major_amazon_overlap=major+retail-union,private_label_fba_count=private,private_label_fba_pct=round(private/n*100,2) if n else None,major_private_fba_overlap=overlap,upstream_status=b['status'],reasons=reasons,hard_flags=hard,status=status,brand_ownership_verified=False,market_share_verified=False,competition_verified=False,provider_origin_authenticated=False,live_authorized=False,purchases_enabled=False,network_requests=0,paid_calls=0,database_writes=0,verified_opportunities=0,production_ready=False)


def brand_fixture(rows,c,major=(),group=False):
    return {r['brand'].casefold():dict(market=c['market'],query=c['query'],observed_at=c['observed_at'],scope='SYNTHETIC_BRAND_OWNERSHIP',owner='FIX-GROUP' if group else f"FIX-O{i}",major=i in major) for i,r in enumerate(rows,1)}


def base(): return [fixture(i,brand=f'Brand {i}') for i in range(1,16)]


def demo():
    c=context(); res=context('IE','RESELLING'); ie=context('IE'); rows=base()
    def run(r,ctx=c,major=(),group=False,missing=False,units=120):
        e=brand_fixture(r,ctx,major,group)
        if missing: e.pop(next(iter(e)))
        return assess(r,brand_evidence=e,seller_units=evidence(r,ctx,units),**ctx)
    overlap=[dict(r,amazon_retail=True,private_label=False) if i<3 else r for i,r in enumerate(rows)]
    low=[dict(r,fulfilment='FBM') if i<8 else r for i,r in enumerate(rows)]
    cases=dict(distributed=run(rows),overlap=run(overlap,major=(1,2,3,4,5)),major_dominated=run(rows,major=tuple(range(1,7))),low_private_fba=run(low),missing_ownership=run(rows,missing=True),grouped_ownership=run(rows,group=True),upstream_rejection=run(rows,units=99),irish_reselling=run(rows,res,major=tuple(range(1,16))),irish_fba=run(rows,ie))
    return dict(phase='3.3C',cases=cases,production_ready=False)

if __name__=='__main__': print(json.dumps(demo(),indent=2))
