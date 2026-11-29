"""Offline reselling discovery. Screening spread is not profit or authorization."""
import json
import re
from collections import Counter
from decimal import Decimal, ROUND_CEILING
from phase40b_discovery import discover, fixture as catalogue_fixture
from phase40a_orchestration import SAFETY, MARKETS
from phase31b_catalogue import normalize_row
from phase31d_offers import process, fixture as offer_fixture, timestamp, money, AS_OF
from phase3d_matching import compare_fixture

FIELDS=set('ref channel marketplace gtin brand model variant pack_count condition price shipping_quote availability buying_option observed_at moq'.split())

def target_identity(row):
    return normalize_row({k:v for k,v in row.items() if k not in ('category','title','placement')})

def screen(market, rows, destinations, sources, *, provider='synthetic', budget=750, reserve=20, gbp_to_eur=None, as_of=AS_OF):
    lane=discover(market,'RESELLING',rows,provider=provider,budget=budget,reserve=reserve)
    out=dict(phase='4.0C',mode='SYNTHETIC_OFFLINE_ONLY',market=market,engine='RESELLING',scope=lane['scope'],assessments=[],**SAFETY)
    if lane['status']=='BLOCKED': return dict(out,status='BLOCKED',counts={},duplicates_removed=0)
    if type(rows) is not list: raise ValueError('EXPLICIT_CATALOGUE_REQUIRED')
    now=timestamp(as_of); currency=MARKETS[market]
    fx=None if gbp_to_eur is None else money(gbp_to_eur)
    if fx is not None and fx<=0: raise ValueError('INVALID_FX')
    if type(destinations) is not dict or type(sources) is not dict: raise ValueError('INVALID_BATCH')
    eligible={p['asin'] for p in lane['products'] if p['status']=='ENRICHMENT_QUEUE'}
    if set(destinations)-eligible or set(sources)-eligible: raise ValueError('UNDISCOVERED_TARGET')
    if any(type(v) is not list for v in [*destinations.values(),*sources.values()]): raise ValueError('INVALID_BATCH')
    if sum(map(len,destinations.values()))>1000 or sum(map(len,sources.values()))>1000: raise ValueError('BATCH_LIMIT')
    identities={}
    for r in rows:
        if type(r) is dict and r.get('marketplace')==market and r.get('placement')=='organic':
            try: ident=target_identity(r)
            except (ValueError,TypeError): continue
            if ident['asin'] in eligible: identities[ident['asin']]=ident
    source_scopes={}
    for asin, batch in sources.items():
        for s in batch:
            if type(s) is dict and all(type(s.get(k)) is str for k in ('channel','marketplace','ref')):
                source_scopes.setdefault((s['channel'],s['marketplace'],s['ref']),set()).add(asin)
    available=Decimal(lane['scope']['available_eur']); duplicates=0
    for asin in sorted(eligible):
        target=identities[asin]; dest=destinations.get(asin,[]); src=sources.get(asin,[])
        reasons=[]; revenue=None
        try:
            if any(normalize_row(r['catalogue'])!=target for r in dest): raise ValueError('DESTINATION_IDENTITY_MISMATCH')
            rep=process(dest,as_of=as_of)
            if rep['invalid_count'] or len(rep['groups'])!=1: raise ValueError('DESTINATION_EVIDENCE_INCOMPLETE')
            g=rep['groups'][0]
            if g['featured_status']=='CONFLICT' or g['excluded'].get('OFFER_CONFLICT'): raise ValueError('DESTINATION_OFFER_CONFLICT')
            if g['minimum'] is None: raise ValueError('DESTINATION_PRICE_UNKNOWN')
            revenue=Decimal(g['minimum'])
        except (ValueError,TypeError,KeyError) as e: reasons.append(str(e) if isinstance(e,ValueError) else 'INVALID_DESTINATION')
        seen={}; conflicts=set()
        for s in src:
            if type(s) is not dict or set(s)!=FIELDS or not isinstance(s['ref'],str) or not re.fullmatch(r'FIX-[A-Z0-9]{1,24}',s['ref']) or s['channel'] not in ('EBAY','AMAZON','WHOLESALE','RETAIL') or s['marketplace'] not in MARKETS: raise ValueError('INVALID_SOURCE')
            key=(s['channel'],s['marketplace'],s['ref'])
            if key in seen:
                if seen[key]==s: duplicates+=1
                else: conflicts.add(key)
            else: seen[key]=s
        if not seen:
            out['assessments'].append(dict(asin=asin,source_ref=None,status='REVIEW_REQUIRED',reasons=sorted(set(reasons+['SOURCE_MISSING'])),**SAFETY)); continue
        for key,s in sorted(seen.items()):
            review=list(reasons); hard=[]; cost=commit=eur=spread=None
            if key in conflicts: review.append('SOURCE_CONFLICT')
            if len(source_scopes[key])>1: review.append('SOURCE_REUSED_ACROSS_TARGETS')
            try:
                m=compare_fixture(s,dict(target,condition='NEW'))
                hard+=m['conflicts']; review+=m['missing_evidence']
                observed=timestamp(s['observed_at'])
                if observed>now: review.append('SOURCE_FUTURE')
                elif (now-observed).total_seconds()>86400: review.append('SOURCE_STALE')
                if s['availability']!='IN_STOCK' or s['buying_option']!='FIXED_PRICE': review.append('SOURCE_NOT_ELIGIBLE')
                if m['asking_price_plus_shipping'] is None: review.append('SOURCE_COST_UNKNOWN')
                else:
                    cost=Decimal(m['asking_price_plus_shipping'])
                    if any(Decimal(s[k]['value'])!=Decimal(s[k]['value']).quantize(Decimal('.01')) for k in ('price','shipping_quote')): review.append('SOURCE_PRICE_PRECISION')
                moq=s['moq']
                if type(moq) is not int or not 1<=moq<=1000000: review.append('MOQ_UNKNOWN_OR_INVALID')
                elif cost is not None:
                    commit=cost*moq
                    if s['marketplace']=='IE': eur=commit
                    elif fx is not None: eur=(commit*fx).quantize(Decimal('.01'),rounding=ROUND_CEILING)
                    else: review.append('FX_REQUIRED')
                    if eur is not None and eur>available: hard.append('PRELIMINARY_BUDGET_EXCEEDED')
                if s['marketplace']!=market: review.append('CROSS_BORDER_COSTS_UNVERIFIED')
                elif cost is not None and revenue is not None and not review and not hard:
                    spread=revenue-cost
                    if spread<=0: hard.append('NONPOSITIVE_PRE_FEE_SPREAD')
            except (ValueError,TypeError,KeyError): review.append('INVALID_SOURCE_EVIDENCE')
            status='REJECTED' if hard else 'REVIEW_REQUIRED' if review else 'ENRICHMENT_QUEUE'
            out['assessments'].append(dict(asin=asin,source_ref=s['ref'],channel=s['channel'],source_market=s['marketplace'],source_currency=MARKETS[s['marketplace']],destination_currency=currency,status=status,reasons=sorted(set(review+hard)),acquisition_per_pack=str(cost) if cost is not None else None,minimum_commitment=str(commit) if commit is not None else None,illustrative_commitment_eur=str(eur) if eur is not None else None,minimum_delivered_price=str(revenue) if revenue is not None else None,pre_fee_spread=str(spread) if spread is not None else None,identity_verified=False,profitability_verified=False,demand_verified=False,**SAFETY))
    return dict(out,status='SYNTHETIC_SCREENING_COMPLETE',counts=dict(Counter(r['status'] for r in out['assessments'])),duplicates_removed=duplicates,eligible_products=len(eligible))

def fixtures(market):
    rows=catalogue_fixture(market); currency=MARKETS[market]; dest={}; src={}
    for n,r in enumerate((rows[0],rows[2]),1):
        cat=target_identity(r); asin=cat['asin']; dest[asin]=[offer_fixture(catalogue=cat,domain='amazon.ie' if market=='IE' else 'amazon.co.uk',currency=currency,item_price='20.00')]
        ident={k:cat[k] for k in ('gtin','brand','model','variant','pack_count')}
        base=dict(ident,ref=f'FIX-S{n}A',channel='EBAY',marketplace=market,condition='NEW',price=dict(currency=currency,value='8.00'),shipping_quote=dict(currency=currency,value='2.00'),availability='IN_STOCK',buying_option='FIXED_PRICE',observed_at=AS_OF,moq=10)
        src[asin]=[base,dict(base),dict(base,ref=f'FIX-S{n}B',pack_count=2),dict(base,ref=f'FIX-S{n}C',shipping_quote=None),dict(base,ref=f'FIX-S{n}D',moq=100),dict(base,ref=f'FIX-S{n}E',price=dict(currency=currency,value='25.00')),dict(base,ref=f'FIX-S{n}F',channel='WHOLESALE',price=dict(currency=currency,value='5.00'),moq=20)]
    return rows,dest,src

def report():
    lanes=[screen(m,*fixtures(m),gbp_to_eur='1.20') for m in MARKETS]
    blocked=[screen(m,[],{}, {},provider=p) for m in MARKETS for p in ('authorized_feed','keepa','amazon_official','dataforseo')]
    return dict(phase='4.0C',mode='SYNTHETIC_OFFLINE_ONLY',lanes=lanes,blocked_provider_routes=blocked,counts=dict(Counter(r['status'] for l in lanes for r in l['assessments'])),**SAFETY)

if __name__=='__main__': print(json.dumps(report(),indent=2,allow_nan=False))
