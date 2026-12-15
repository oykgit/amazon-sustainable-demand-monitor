"""Offline Keepa-shaped history mapping. No network, purchasing or database writes."""
import datetime as dt
import statistics
import re
import json
import hashlib
from pathlib import Path
UTC=dt.timezone.utc
EPOCH=dt.datetime(2011,1,1,tzinfo=UTC)

def months(as_of):
    end=as_of.date().replace(day=1)
    out=[]
    for _ in range(12):
        start=(end-dt.timedelta(days=1)).replace(day=1)
        out.append((start,end)); end=start
    return out[::-1]

def parse_pairs(raw,as_of):
    if raw is None: return []
    if not isinstance(raw,list) or len(raw)%2 or len(raw)>200000: raise ValueError('INVALID_SERIES')
    out=[]
    for t,v in zip(raw[::2],raw[1::2]):
        if type(t) is not int or type(v) is not int or not 0<=t<=50000000 or not -2147483648<=v<=2147483647: raise ValueError('INVALID_POINT')
        stamp=EPOCH+dt.timedelta(minutes=t)
        if stamp>as_of or (out and stamp<=out[-1][0]): raise ValueError('INVALID_TIME_ORDER')
        out.append((stamp,v))
    return out

def summarize(points,start,end,minimum=1):
    # Observed change points only. No interpolation or invented coverage.
    a=dt.datetime.combine(start,dt.time(),UTC); b=dt.datetime.combine(end,dt.time(),UTC)
    observed=[(t,v) for t,v in points if a<=t<b and v>=minimum]
    return {'points':len(observed),'distinct_days':len({t.date() for t,v in observed}), 'median_observed':statistics.median(v for t,v in observed) if observed else None}

def assess(product,as_of):
    if as_of.tzinfo is None: raise ValueError('UTC_REQUIRED')
    as_of=as_of.astimezone(UTC)
    if product.get('domainId')!=2 or not re.fullmatch('[A-Z0-9]{10}',product.get('asin','')): raise ValueError('INVALID_IDENTITY')
    csv=product.get('csv') or []
    if not isinstance(csv,list): raise ValueError('INVALID_CSV')
    def series(i): return parse_pairs(csv[i] if len(csv)>i else None,as_of)
    price,rank,offers=series(1),series(3),series(11)
    sold=parse_pairs(product.get('monthlySoldHistory'),as_of)
    rows=[]
    for a,b in months(as_of):
        rows.append(dict(month=a.strftime('%Y-%m'),price_pence=summarize(price,a,b),sales_rank=summarize(rank,a,b),new_offer_count=summarize(offers,a,b,0),monthly_sold_indicator=summarize(sold,a,b),actual_units=None))
    # Change-point medians are descriptive, not time-weighted monthly medians.
    coverage={k:sum(r[k]['distinct_days']>=3 for r in rows) for k in ('price_pence','sales_rank','new_offer_count','monthly_sold_indicator')}
    prices=[r['price_pence']['median_observed'] for r in rows if r['price_pence']['distinct_days']>=3]
    ratio=max(prices)/min(prices) if len(prices)==12 else None
    reasons=['ACTUAL_UNIT_COUNTS_UNVERIFIED','SELLER_IDENTITIES_UNVERIFIED','CLASSIFICATION_UNVERIFIED']
    if any(coverage[k]<12 for k in ('price_pence','sales_rank')): reasons.append('SPARSE_CHANGE_POINT_EVIDENCE')
    if ratio is not None and ratio>1.5: reasons.append('OBSERVED_PRICE_VARIABILITY')
    return dict(asin=product['asin'],marketplace='Amazon UK',evidence_kind='SIMULATED',status='PENDING_EVIDENCE',months=rows,months_with_three_observation_days=coverage,observed_price_ratio=ratio,actual_sales=None,unique_sellers=None,buy_box_concentration=None,seasonality_verified=False,commercial_eligible=False,reasons=reasons)

def main():
    import argparse
    p=argparse.ArgumentParser(); p.add_argument('--output',required=True); a=p.parse_args()
    as_of=dt.datetime(2026,12,15,tzinfo=UTC)
    csv=[None]*12
    for i,v in [(1,1200),(3,2000),(11,5)]:
        csv[i]=[x for start,end in months(as_of) for day in (2,10,20) for x in (int((dt.datetime.combine(start,dt.time(),UTC)+dt.timedelta(days=day)-EPOCH).total_seconds()/60),v+day)]
    product={'asin':'TEST000001','domainId':2,'csv':csv}
    report={'status':'OFFLINE_HISTORY_MAPPING_READY','product':assess(product,as_of),'provider_requests':0,'database_writes':0,'live_enabled':False,'production_ready':False,'input_sha256':hashlib.sha256(json.dumps(product,sort_keys=True).encode()).hexdigest()}
    Path(a.output).write_text(json.dumps(report,indent=2)+'\n'); print(report['status'])
if __name__=='__main__': main()
