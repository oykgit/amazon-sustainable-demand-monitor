"""Offline daily historical evidence quality; not a demand or origin verifier."""
from collections import Counter, defaultdict
from datetime import date, timedelta
import json
import re
from phase31e_history import month_keys, value_of, MAX_POINTS
from phase31b_catalogue import normalize_row
from phase31c_marketplace import MARKETS
from phase31a_providers import MODES

REQUIRED = {'PRICE':'NEW','SALES_RANK':'RANK','OFFER_COUNT':'OFFERS','AVAILABILITY':'STOCK'}
MIN_DAYS = 8
MAX_GAP = 14
MAX_AGE = 45

def assess(rows, *, market, asin, as_of, months=12, engine='RESELLING', source='synthetic'):
    if type(as_of) is not date or type(months) is not int or months not in (12,24) or engine not in MODES or source not in ('synthetic','normalized_fixture','keepa_fixture'):
        raise ValueError('INVALID_CONTEXT')
    asin=normalize_row({'marketplace':market,'asin':asin})['asin']
    if not asin or (source=='keepa_fixture' and market!='UK'): raise ValueError('INVALID_CONTEXT')
    if type(rows) is not list or len(rows)>MAX_POINTS: raise ValueError('INVALID_BATCH')
    keys=month_keys(as_of,months); start=date.fromisoformat(keys[0]+'-01'); end=as_of.replace(day=1)-timedelta(days=1)
    points=defaultdict(dict); conflicts=set(); categories=set(); invalid=outside=duplicates=0
    for r in rows:
        try:
            if type(r) is not dict or set(r)-{'market','asin','date','kind','series','value','currency','rank_category'}: raise ValueError()
            if r['market']!=market or normalize_row({'marketplace':market,'asin':r['asin']})['asin']!=asin: raise ValueError()
            k=r['kind']; s=r['series']; cat=r.get('rank_category')
            if k not in REQUIRED or REQUIRED.get(k)!=s and not (k=='PRICE' and s=='AMAZON'): raise ValueError()
            if r['currency']!=(MARKETS[market][1] if k=='PRICE' else None): raise ValueError()
            if k=='SALES_RANK':
                if cat is not None and (type(cat) is not str or not re.fullmatch(r'[A-Za-z0-9_-]{1,64}',cat)): raise ValueError()
            elif cat is not None: raise ValueError()
            d=date.fromisoformat(r['date']); v=value_of(k,r['value'])
            if d>as_of: raise ValueError()
        except (ValueError,TypeError,KeyError,ArithmeticError,OverflowError):
            invalid+=1; continue
        if not start<=d<=end: outside+=1; continue
        if k=='SALES_RANK': categories.add(cat)
        key=(k,s,d); g=points[(k,s)]; payload=(v,cat)
        if key in conflicts: continue
        if d in g:
            if g[d]==payload: duplicates+=1
            else: conflicts.add(key); del g[d]
        else: g[d]=payload
    reports=[]
    for k,s in REQUIRED.items():
        g=points[(k,s)]; days=sorted(d for d,(v,c) in g.items() if not (k=='AVAILABILITY' and v=='UNKNOWN'))
        counts=Counter(d.strftime('%Y-%m') for d in days)
        dense=sum(counts[m]>=MIN_DAYS for m in keys)
        gaps=([ (days[0]-start).days, (end-days[-1]).days ]+[(b-a).days-1 for a,b in zip(days,days[1:])]) if days else [(end-start).days+1]
        gap=max(gaps); age=(as_of-days[-1]).days if days else None
        reasons=[]
        if dense!=months: reasons.append('LOW_MONTHLY_DENSITY')
        if gap>MAX_GAP: reasons.append('LONG_GAP')
        if age is None or age>MAX_AGE: reasons.append('STALE_OR_MISSING')
        if any(c[:2]==(k,s) for c in conflicts): reasons.append('CONFLICTING_DAYS')
        if k=='SALES_RANK' and (len(categories)!=1 or None in categories): reasons.append('RANK_CATEGORY_UNRESOLVED')
        reports.append(dict(kind=k,series=s,usable_days=len(days),unknown_days=len(g)-len(days),monthly_days={m:counts[m] for m in keys},missing_months=[m for m in keys if not counts[m]],dense_months=dense,longest_unobserved_days=gap,latest_age_days=age,reasons=reasons,quality_score=round(100*dense/months,2)))
    reasons=[]
    if invalid: reasons.append('INVALID_INPUT_PRESENT')
    if conflicts: reasons.append('CONFLICTING_INPUT_PRESENT')
    if any(r['reasons'] for r in reports): reasons.append('SERIES_QUALITY_INSUFFICIENT')
    return dict(phase='3.2A',mode='OFFLINE_QUALITY_ONLY',market=market,asin=asin,source=source,engine=engine,window=keys,input_count=len(rows),invalid_count=invalid,outside_window=outside,duplicates_removed=duplicates,conflicting_days=len(conflicts),accepted_observations=sum(map(len,points.values())),series=reports,quality_score=round(sum(r['quality_score'] for r in reports)/4,2),quality_status='INSUFFICIENT_EVIDENCE' if reasons else 'STRUCTURAL_QUALITY_PASS',reasons=reasons,provider_origin_authenticated=False,continuous_coverage_verified=False,demand_verified=False,sales_volume_verified=False,live_authorized=False,purchases_enabled=False,network_requests=0,paid_calls=0,database_writes=0,verified_opportunities=0)

def fixture(as_of, months=12, dense=True, market='UK'):
    rows=[]
    for m in month_keys(as_of,months):
        for day in (range(1,29,3) if dense else [15]):
            for k,s,v in [('PRICE','NEW','20.00'),('SALES_RANK','RANK',1000),('OFFER_COUNT','OFFERS',3),('AVAILABILITY','STOCK','IN_STOCK')]:
                r=dict(market=market,asin='B000TEST01',date=f'{m}-{day:02d}',kind=k,series=s,value=v,currency=MARKETS[market][1] if k=='PRICE' else None)
                if k=='SALES_RANK': r['rank_category']='fixture_category'
                rows.append(r)
    return rows

def demo():
    end=date(2026,11,28)
    return dict(phase='3.2A',status='COMPLETE',cases={name:assess(fixture(end,months,dense,market),market=market,asin='B000TEST01',as_of=end,months=months) for name,months,dense,market in [('dense_12',12,True,'UK'),('sparse_12',12,False,'UK'),('dense_24',24,True,'IE')]})

if __name__=='__main__': print(json.dumps(demo(),indent=2))
