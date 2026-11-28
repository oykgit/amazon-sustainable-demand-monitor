"""Offline historical evidence contract. Observed months are not continuous coverage."""
from collections import defaultdict, Counter
from datetime import datetime, date, timezone, timedelta
from decimal import Decimal, InvalidOperation
from statistics import median
import json
from phase31c_marketplace import MARKETS, route
from phase31a_providers import MODES
from phase31b_catalogue import normalize_row
from keepa_normalizer import normalize as normalize_keepa

KINDS = {'PRICE', 'SALES_RANK', 'OFFER_COUNT', 'AVAILABILITY'}
MAX_POINTS = 30000

def month_keys(as_of, months):
    n = as_of.year*12+as_of.month-1
    return [f'{i//12:04d}-{i%12+1:02d}' for i in range(n-months,n)]

def value_of(kind, value):
    if kind == 'AVAILABILITY':
        if value not in ('IN_STOCK','OUT_OF_STOCK','UNKNOWN'): raise ValueError('INVALID_AVAILABILITY')
        return value
    if kind in ('SALES_RANK','OFFER_COUNT'):
        if type(value) is not int or not (int(kind=='SALES_RANK') <= value <= 10**9): raise ValueError('INVALID_COUNT')
        return value
    if type(value) not in (str,int,float): raise ValueError('INVALID_PRICE')
    try: v=Decimal(str(value))
    except InvalidOperation: raise ValueError('INVALID_PRICE') from None
    if not v.is_finite() or not 0<v<=1000000 or v!=v.quantize(Decimal('.01')): raise ValueError('INVALID_PRICE')
    return v

def analyse(rows, *, as_of, months=12, engine='RESELLING', source='synthetic'):
    if type(as_of) is not date or months not in (12,24) or engine not in MODES or source not in ('synthetic','keepa_fixture','normalized_fixture'):
        raise ValueError('INVALID_CONTEXT')
    if type(rows) is not list or len(rows)>MAX_POINTS: raise ValueError('INVALID_BATCH')
    keys=month_keys(as_of,months); groups=defaultdict(dict); conflicts=set(); invalid=Counter(); duplicates=outside=0
    for r in rows:
        try:
            if type(r) is not dict or set(r)!={'market','asin','date','kind','value','currency','series'}: raise ValueError('INVALID_FIELDS')
            m=r['market']; a=normalize_row({'marketplace':m,'asin':r['asin']})['asin']; k=r['kind']; s=r['series']
            if not a or k not in KINDS or s not in ('AMAZON','NEW','RANK','OFFERS','STOCK'): raise ValueError('INVALID_SERIES')
            if s not in {'PRICE':('AMAZON','NEW'),'SALES_RANK':('RANK',),'OFFER_COUNT':('OFFERS',),'AVAILABILITY':('STOCK',)}[k]: raise ValueError('INVALID_SERIES')
            if r['currency']!=(MARKETS[m][1] if k=='PRICE' else None): raise ValueError('CURRENCY_MISMATCH')
            if source=='keepa_fixture' and m!='UK': raise ValueError('UNVERIFIED_SCOPE')
            d=date.fromisoformat(r['date']); v=value_of(k,r['value'])
            if d>as_of: raise ValueError('FUTURE_OBSERVATION')
        except (ValueError,TypeError,KeyError,InvalidOperation,OverflowError) as e:
            invalid['INVALID_OBSERVATION']+=1; continue
        if d.isoformat()[:7] not in keys: outside+=1; continue
        group=(m,a,k,s); g=groups[group]; key=(group,d)
        if key in conflicts: continue
        if d in g:
            if g[d]==v: duplicates+=1
            else: conflicts.add(key); del g[d]
        else: g[d]=v
    reports=[]
    for (m,a,k,s), points in sorted(groups.items()):
        bucket=defaultdict(list)
        for d,v in points.items(): bucket[d.isoformat()[:7]].append(v)
        missing=[x for x in keys if x not in bucket]; stats={}; monthly={}
        if k!='AVAILABILITY':
            monthly={x:str(median(bucket[x])) for x in keys if x in bucket}
            vals=[Decimal(x) for x in monthly.values()]
            if vals:
                mid=median(vals); stats={'min_monthly_median':str(min(vals)), 'median_monthly_median':str(mid),'max_monthly_median':str(max(vals)), 'relative_range':str(round((max(vals)-min(vals))/mid,4)) if mid else None}
        else: stats={'observed_state_counts':dict(Counter(points.values()))}
        reports.append(dict(market=m,asin=a,kind=k,series=s,observed_months=len(bucket),missing_months=missing,observations=len(points),monthly_medians=monthly,statistics=stats,coverage_status='ALL_MONTHS_OBSERVED' if not missing else 'GAPS_PRESENT',continuous_coverage_verified=False))
    return dict(phase='3.1E',mode='OFFLINE_HISTORY_ONLY',status='COMPLETE',source=source,engine=engine,window_months=months,window=keys,input_count=len(rows),invalid_count=sum(invalid.values()),outside_window=outside,duplicates_removed=duplicates,conflicting_dates=len(conflicts),series=reports,network_requests=0,paid_calls=0,database_writes=0,live_authorized=False,purchases_enabled=False,verified_opportunities=0,demand_verified=False,sales_volume_verified=False,provider_origin_authenticated=False)

def keepa_fixture(payload, asin, *, as_of, months=12, engine='RESELLING'):
    # Existing normalizer preserves separate Amazon/New series and drops unavailable sentinels.
    raw=normalize_keepa(payload,asin,market='UK'); rows=[]
    for p in raw['observations']:
        rows.append(dict(market='UK',asin=p['asin'],date=p['observed_date'],kind='SALES_RANK' if p['source_field']=='SALES' else 'PRICE',value=p['value'],currency=p['currency'],series='RANK' if p['source_field']=='SALES' else p['source_field']))
    result=analyse(rows,as_of=as_of,months=months,engine=engine,source='keepa_fixture'); result['normalizer_omissions']=raw['omitted']; return result

def token_plan(market, engine, requested, budget):
    if type(requested) is not int or type(budget) is not int or min(requested,budget)<0: raise ValueError('INVALID_BUDGET')
    p=route('keepa',market,'history',engine)
    return dict(market=market,requested_tokens=requested,illustrative_budget=budget,within_budget=requested<=budget,provider_status=p['status'],authorized_tokens=0,paid_calls=0,live_authorized=False)

def demo():
    end=date(2026,11,28); rows=[]
    for i,k in enumerate(month_keys(end,12)):
        for kind,series,val,currency in [('PRICE','NEW',2000+i,'GBP'),('SALES_RANK','RANK',1000+i*10,None),('OFFER_COUNT','OFFERS',3,None),('AVAILABILITY','STOCK','IN_STOCK',None)]:
            rows.append(dict(market='UK',asin='B000TEST01',date=k+'-15',kind=kind,series=series,value=str(Decimal(val)/100) if kind=='PRICE' else val,currency=currency))
    rows.append(dict(rows[0])); rows.append(dict(rows[0],currency='EUR'))
    r=analyse(rows,as_of=end); r['token_plans']=[token_plan(m,'RESELLING',10,20) for m in MARKETS]; return r

if __name__=='__main__': print(json.dumps(demo(),indent=2))
