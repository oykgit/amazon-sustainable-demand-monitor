"""Synthetic-only catalogue identification. No provider transport or persistence."""
import json
import re
from collections import Counter, defaultdict
from phase31a_providers import plan
from phase3d_matching import gtin, normalized

FIELDS = frozenset({'marketplace','asin','gtin','isbn','brand','model','variant','pack_count'})
MAX_ROWS = 1000


def compact(value):
    if type(value) is not str or len(value)>40 or not re.fullmatch(r'[0-9Xx -]+',value):
        raise ValueError('INVALID_IDENTIFIER')
    return value.replace(' ','').replace('-','').upper()


def isbn13(value):
    code=compact(value)
    if re.fullmatch(r'[0-9]{9}[0-9X]',code):
        digits=[int(c) for c in code[:9]]+[10 if code[-1]=='X' else int(code[-1])]
        if sum((10-i)*d for i,d in enumerate(digits))%11:
            raise ValueError('INVALID_ISBN')
        prefix='978'+code[:9]
        return prefix+str((-sum(int(c)*(1 if i%2==0 else 3) for i,c in enumerate(prefix)))%10)
    if re.fullmatch(r'97[89][0-9]{10}',code):
        gtin(code)
        return code
    raise ValueError('INVALID_ISBN')


def normalize_row(row):
    if type(row) is not dict or set(row)-FIELDS:
        raise ValueError('INVALID_FIELDS')
    market=row.get('marketplace')
    if market not in ('UK','IE'):
        raise ValueError('INVALID_MARKET')
    a=row.get('asin')
    if a is not None:
        if type(a) is not str or not re.fullmatch(r'[A-Za-z0-9]{10}',a):
            raise ValueError('INVALID_ASIN')
        a=a.upper()
    g=gtin(compact(row['gtin'])) if row.get('gtin') is not None else None
    book=isbn13(row['isbn']) if row.get('isbn') is not None else None
    if book and g and g!=book.zfill(14):
        raise ValueError('ISBN_GTIN_CONFLICT')
    if book:
        g=book.zfill(14)
    # A numeric/book ASIN is not inferred from ISBN. Explicit ASIN required.
    result=dict(marketplace=market,asin=a,gtin=g)
    for key in ('brand','model','variant'):
        val=row.get(key)
        n=normalized(val)
        if val is not None and not n:
            raise ValueError('INVALID_ATTRIBUTE')
        result[key]=n
    pack=row.get('pack_count')
    if pack is not None and (type(pack) is not int or not 1<=pack<=10000):
        raise ValueError('INVALID_PACK')
    result['pack_count']=pack
    return result


def identify(rows, *, provider='synthetic', engine='RESELLING'):
    if provider!='synthetic' or engine not in ('RESELLING','FBA_LAUNCH'):
        raise ValueError('OFFLINE_ONLY')
    if type(rows) is not list or len(rows)>MAX_ROWS:
        raise ValueError('INVALID_BATCH')
    for market in ('UK','IE'):
        if plan(provider,market,'catalogue',engine,environ={})['status']!='SYNTHETIC_CONTRACT_ONLY':
            raise ValueError('PROVIDER_BLOCKED')
    valid=[]; rejected=0; duplicates=0; seen=set()
    for row in rows:
        try:
            r=normalize_row(row)
        except ValueError:
            rejected+=1; continue
        key=tuple(r.values())
        if key in seen:
            duplicates+=1; continue
        seen.add(key); valid.append(r)
    by_asin=defaultdict(list); by_gtin=defaultdict(list)
    for r in valid:
        if r['asin']: by_asin[(r['marketplace'],r['asin'])].append(r)
        if r['gtin']: by_gtin[(r['marketplace'],r['gtin'])].append(r)
    attrs=('gtin','brand','model','variant','pack_count')
    results=[]
    for r in valid:
        conflicts=set()
        for peer in by_asin.get((r['marketplace'],r['asin']),[]):
            for k in attrs:
                if r[k] is not None and peer[k] is not None and r[k]!=peer[k]: conflicts.add(k.upper()+'_CONFLICT')
        peers=by_gtin.get((r['marketplace'],r['gtin']),[])
        if len({p['asin'] for p in peers if p['asin']})>1:
            conflicts.add('MULTIPLE_ASINS_FOR_GTIN')
        for peer in peers:
            for k in attrs[1:]:
                if r[k] is not None and peer[k] is not None and r[k]!=peer[k]: conflicts.add(k.upper()+'_CONFLICT')
        missing=[k.upper()+'_UNKNOWN' for k in ('asin',)+attrs if r[k] is None]
        status='REJECT_CONFLICT' if conflicts else 'REVIEW_REQUIRED' if missing else 'STRUCTURED_CATALOGUE_CANDIDATE'
        # Report excludes raw identifiers and free-text attributes.
        results.append(dict(marketplace=r['marketplace'],status=status,conflicts=sorted(conflicts),missing=missing,identity_verified=False))
    counts=Counter(r['status'] for r in results)
    return dict(phase='3.1B',mode='SYNTHETIC_OFFLINE_ONLY',engine=engine,status='COMPLETE',input_count=len(rows),invalid_count=rejected,duplicates_removed=duplicates,unique_records=len(valid),counts=dict(counts),results=results,network_requests=0,paid_calls=0,database_writes=0,live_authorized=False,purchases_enabled=False,verified_opportunities=0)


def demo():
    base=dict(marketplace='UK',asin='B000TEST01',gtin='4006381333931',brand='Fixture',model='X1',variant='Blue',pack_count=1)
    return identify([base,dict(base),dict(base,marketplace='IE'),dict(base,asin='B000TEST02',gtin='9780140328721',pack_count=None),dict(base,asin='B000TEST03',gtin='3017620422003'),dict(base,asin='B000TEST03',gtin='3017620422003',pack_count=2),dict(base,asin='bad')])

if __name__=='__main__':
    print(json.dumps(demo(),indent=2))
