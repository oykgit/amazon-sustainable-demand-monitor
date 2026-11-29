"""Bounded synthetic keyword and catalogue discovery; no transport or persistence."""
import json
import re
from collections import Counter, defaultdict
from phase40a_orchestration import route, MARKETS, ENGINES, SAFETY
from phase31b_catalogue import normalize_row

CATEGORIES = {'home_storage': ('drawer organizer', 'storage basket'),
              'office': ('desk organizer', 'document holder'),
              'garden': ('plant label', 'garden twine')}
MODIFIERS = ('compact', 'reusable')
MAX_ROWS = 1000
STOP = frozenset(('the','a','an','for','and','with','of','in'))


def keyword(value):
    if type(value) is not str or len(value)>100 or not re.fullmatch(r'[A-Za-z0-9 -]+',value):
        raise ValueError('INVALID_KEYWORD')
    words=value.lower().replace('-',' ').split()
    meaningful=[w for w in words if w not in STOP and not w.isdigit()]
    if not 2<=len(meaningful)<=8 or len(set(meaningful))!=len(meaningful):
        raise ValueError('LOW_KEYWORD_QUALITY')
    return ' '.join(words)


def expand(categories):
    if type(categories) not in (list,tuple) or not categories or len(categories)>len(CATEGORIES) or any(type(c) is not str or c not in CATEGORIES for c in categories):
        raise ValueError('INVALID_CATEGORIES')
    if len(set(categories))!=len(categories): raise ValueError('DUPLICATE_CATEGORY')
    return [dict(category=c,keyword=keyword(q)) for c in sorted(categories) for seed in CATEGORIES[c] for q in (seed,*(m+' '+seed for m in MODIFIERS))]


def tokens(value):
    return set(re.findall(r'[a-z0-9]+',value.lower()))-STOP


def discover(market,engine,rows=None,*,provider='synthetic',categories=tuple(CATEGORIES),budget=750,reserve=20):
    scope=route(market,engine,provider=provider,budget=budget,reserve=reserve)
    result=dict(scope=scope,queries=[],products=[],niches=[],**SAFETY)
    if scope['status']=='PROVIDER_BLOCKED':
        return dict(result,status='BLOCKED')
    queries=expand(categories)
    if rows is None: rows=fixture(market)
    if type(rows) is not list or len(rows)>MAX_ROWS: raise ValueError('INVALID_BATCH')
    result['queries']=queries
    groups=defaultdict(list); seen=set(); excluded=Counter()
    fields={'category','title','placement','marketplace','asin','gtin','brand','model','variant','pack_count','isbn'}
    for r in rows:
        try:
            if type(r) is not dict or set(r)-fields: raise ValueError('INVALID_FIELDS')
            if r.get('marketplace')!=market: raise ValueError('MARKET_MISMATCH')
            if r.get('category') not in CATEGORIES: raise ValueError('INVALID_CATEGORY')
            if r['category'] not in categories: excluded['OUTSIDE_CATEGORY']+=1; continue
            if r.get('placement')!='organic': excluded['NON_ORGANIC_OR_UNKNOWN']+=1; continue
            title=r.get('title')
            if type(title) is not str or not 1<=len(title)<=300 or not title.isprintable(): raise ValueError('INVALID_TITLE')
            ident=normalize_row({k:v for k,v in r.items() if k not in ('category','title','placement')})
            if not ident['asin']: raise ValueError('ASIN_REQUIRED')
            key=json.dumps([ident,r['category'],title.casefold()],sort_keys=True)
            if key in seen: excluded['DUPLICATE_RECORD']+=1; continue
            seen.add(key)
            matches=[q['keyword'] for q in queries if q['category']==r['category'] and tokens(q['keyword'])<=tokens(title)]
            groups[ident['asin']].append((ident,r['category'],matches))
        except (ValueError,TypeError) as exc:
            excluded[str(exc) if isinstance(exc,ValueError) else 'INVALID_RECORD']+=1
    by_gtin=defaultdict(set)
    for asin,records in groups.items():
        for ident,_,_ in records:
            if ident['gtin']: by_gtin[ident['gtin']].add(asin)
    for asin,records in sorted(groups.items()):
        attrs=('gtin','brand','model','variant','pack_count')
        conflicts=[k.upper()+'_CONFLICT' for k in attrs if len({r[0][k] for r in records if r[0][k] is not None})>1]
        if any(len(by_gtin[r[0]['gtin']])>1 for r in records if r[0]['gtin']): conflicts.append('MULTIPLE_ASINS_FOR_GTIN')
        if len({r[1] for r in records})>1: conflicts.append('CATEGORY_CONFLICT')
        matched=sorted({q for _,_,qs in records for q in qs})
        missing=[k.upper()+'_UNKNOWN' for k in attrs if any(r[0][k] is None for r in records)]
        status='REJECT_CONFLICT' if conflicts else 'NO_RELEVANT_QUERY' if not matched else 'REVIEW_REQUIRED' if missing else 'ENRICHMENT_QUEUE'
        result['products'].append(dict(market=market,engine=engine,currency=MARKETS[market],asin=asin,category=records[0][1] if not conflicts else None,matched_keywords=matched,relevance_tokens=max((len(tokens(q)) for q in matched),default=0),status=status,conflicts=conflicts,missing=missing,identity_verified=False,demand_verified=False,**SAFETY))
    result['products'].sort(key=lambda p:({'ENRICHMENT_QUEUE':0,'REVIEW_REQUIRED':1,'NO_RELEVANT_QUERY':2,'REJECT_CONFLICT':3}[p['status']],-p['relevance_tokens'],p['asin']))
    if engine=='FBA_LAUNCH':
        for q in queries:
            refs=[p['asin'] for p in result['products'] if p['status']=='ENRICHMENT_QUEUE' and p['category']==q['category'] and q['keyword'] in p['matched_keywords']]
            if refs: result['niches'].append(dict(**q,reference_asins=refs,status='NICHE_RESEARCH_ONLY',manufacturing_spec_verified=False,**SAFETY))
    return dict(result,status='SYNTHETIC_DISCOVERY_COMPLETE',input_count=len(rows),excluded=dict(excluded),unique_products=len(groups),counts=dict(Counter(p['status'] for p in result['products'])))


def fixture(market):
    def row(n,cat,title,gtin=None,**kw):
        return dict(dict(marketplace=market,asin=f'B40B{n:06d}',category=cat,title=title,placement='organic',gtin=gtin,brand='Fixture',model=f'M{n}',variant='Standard',pack_count=1),**kw)
    a=row(1,'home_storage','Compact drawer organizer','4006381333931')
    b=row(2,'office','Reusable document holder','9780140328721')
    c=row(3,'garden','Reusable plant label')
    d=row(4,'office','Desk organizer','3017620422003')
    return [a,dict(a),b,c,d,dict(d,pack_count=2),row(5,'garden','Unrelated fixture'),row(6,'office','Desk organizer',placement='sponsored'),row(7,'office','Desk organizer',asin='bad'),dict(a,marketplace='UK' if market=='IE' else 'IE')]


def report():
    lanes=[discover(m,e) for m in MARKETS for e in ENGINES]
    blocked=[discover(m,e,provider=p) for m in MARKETS for e in ENGINES for p in ('authorized_feed','keepa','amazon_official','dataforseo')]
    products=[p for l in lanes for p in l['products']]
    return dict(phase='4.0B',mode='SYNTHETIC_OFFLINE_ONLY',lanes=lanes,blocked_provider_routes=blocked,query_routes=sum(len(l['queries']) for l in lanes),product_assessments=len(products),niche_routes=sum(len(l['niches']) for l in lanes),counts=dict(Counter(p['status'] for p in products)),**SAFETY)

if __name__=='__main__': print(json.dumps(report(),indent=2,allow_nan=False))
