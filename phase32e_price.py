"""Offline observation-based price and availability screening, not a sale forecast."""
from collections import defaultdict, Counter
from datetime import date
from decimal import Decimal, ROUND_DOWN
from statistics import median
import json
from phase32a_quality import assess, fixture
from phase32c_sustained import screen
from phase32d_seasonality import assess_seasonality
from phase31e_history import value_of
from phase31c_marketplace import MARKETS


def assess_price(rows, *, market, asin, as_of, months=12, engine='RESELLING', source='synthetic'):
    ctx=dict(market=market,asin=asin,as_of=as_of,engine=engine,source=source)
    q=assess(rows,months=months,**ctx)
    result=dict(q,phase='3.2E',mode='OFFLINE_PRICE_AVAILABILITY',status='INSUFFICIENT_EVIDENCE',
                currency=MARKETS[market][1],screening_candidate=False,upstream_status=None,
                price=None,availability=None,offers=None,profitability_verified=False,
                price_forecast_verified=False,availability_continuous_verified=False)
    if q['quality_status']!='STRUCTURAL_QUALITY_PASS': return result
    upstream=(screen(rows,**ctx) if months==12 else assess_seasonality(rows,**ctx))
    result['upstream_status']=upstream['status']
    keys=q['window']; data=defaultdict(dict)
    for r in rows:
        k=r['kind']; d=r['date']
        if d[:7] in keys and (k!='PRICE' or r['series']=='NEW'):
            data[k][d]=value_of(k,r['value'])
    def monthly(k):
        return [median([v for d,v in data[k].items() if d[:7]==m]) for m in keys]
    p=monthly('PRICE'); o=monthly('OFFER_COUNT'); center=median(p)
    def pct(a,b): return round(float(100*(b-a)/a),2)
    # Compare unrounded ratios for decisions, rounded figures for display.
    price_change=(median(p[-3:])-median(p[:3]))/median(p[:3])
    price_range=(max(p)-min(p))/center
    # Lower quartile by nearest rank on completed monthly medians, capped by recent median.
    conservative=min(sorted(p)[(len(p)+3)//4-1],median(p[-3:])).quantize(Decimal('.01'),rounding=ROUND_DOWN)
    result['price']=dict(monthly=[dict(month=m,median=str(v)) for m,v in zip(keys,p)],
        observed_min=str(min(data['PRICE'].values())),observed_max=str(max(data['PRICE'].values())),
        median_monthly=str(center),recent_median=str(median(p[-3:])),change_pct=pct(median(p[:3]),median(p[-3:])),
        relative_range_pct=round(float(100*price_range),2),conservative_reference=str(conservative))
    states=data['AVAILABILITY']; counts=Counter(states.values()); usable=counts['IN_STOCK']+counts['OUT_OF_STOCK']
    run=longest=0; last=None
    # Only consecutive observed out-of-stock samples, not continuous stockout days.
    for d,v in sorted(states.items()):
        current=date.fromisoformat(d)
        run=run+1 if v=='OUT_OF_STOCK' and last is not None and (current-last).days<=14 else int(v=='OUT_OF_STOCK')
        longest=max(run,longest); last=current
    stock_months=[]
    for m in keys:
        c=Counter(v for d,v in states.items() if d[:7]==m); n=c['IN_STOCK']+c['OUT_OF_STOCK']
        stock_months.append(dict(month=m,in_stock=c['IN_STOCK'],out_of_stock=c['OUT_OF_STOCK'],unknown=c['UNKNOWN'],observed_in_stock_pct=round(100*c['IN_STOCK']/n,2)))
    result['availability']=dict(observed_states=dict(counts),observed_in_stock_pct=round(100*counts['IN_STOCK']/usable,2),longest_out_of_stock_sample_run=longest,monthly=stock_months)
    offer_center=median(o); offer_range=(max(o)-min(o))/offer_center if offer_center else None
    result['offers']=dict(monthly=[dict(month=m,median=v) for m,v in zip(keys,o)],median_monthly=offer_center,relative_range_pct=round(100*offer_range,2) if offer_range is not None else None,zero_offer_months=sum(v==0 for v in o))
    reasons=[]
    if price_change<=Decimal('-.20'): reasons.append('PRICE_DETERIORATION')
    if price_range>=Decimal('.40'): reasons.append('PRICE_VOLATILITY')
    if counts['IN_STOCK']/usable<.80: reasons.append('LOW_OBSERVED_AVAILABILITY')
    if longest>=5: reasons.append('REPEATED_STOCKOUT_SAMPLES')
    if any(x['observed_in_stock_pct']<60 for x in stock_months): reasons.append('WEAK_AVAILABILITY_MONTH')
    if counts['UNKNOWN']/(usable+counts['UNKNOWN'])>.10: reasons.append('UNKNOWN_AVAILABILITY')
    if offer_center==0 or any(v==0 for v in o): reasons.append('ZERO_OFFER_MONTH')
    if offer_range is not None and offer_range>=1: reasons.append('OFFER_COUNT_VOLATILITY')
    if not upstream['screening_candidate']: reasons.append('UPSTREAM_NOT_CANDIDATE')
    result.update(reasons=reasons,status='REJECT_PRICE_DETERIORATION' if 'PRICE_DETERIORATION' in reasons else 'REVIEW_REQUIRED' if reasons else 'SYNTHETIC_PRICE_AVAILABILITY_CANDIDATE',screening_candidate=not reasons)
    return result


def demo():
    end=date(2026,11,28); cases={}
    specs=[('stable',12,'UK','RESELLING'),('declining',12,'UK','RESELLING'),('volatile',12,'IE','FBA_LAUNCH'),('stockout',24,'IE','RESELLING'),('offer_change',24,'UK','FBA_LAUNCH'),('weak_rank',12,'UK','RESELLING'),('sparse',12,'UK','RESELLING'),('stable_24',24,'IE','FBA_LAUNCH')]
    for name,n,m,e in specs:
        rows=fixture(end,n,name!='sparse',m); ix={k:i for i,k in enumerate(sorted({r['date'][:7] for r in rows}))}
        for r in rows:
            i=ix[r['date'][:7]]
            if r['kind']=='SALES_RANK' and name=='weak_rank': r['value']=20000
            if r['kind']=='PRICE' and name=='declining': r['value']=str(30-i)
            if r['kind']=='PRICE' and name=='volatile': r['value']='15' if i%3==1 else '30'
            if r['kind']=='AVAILABILITY' and name=='stockout' and i in (4,5): r['value']='OUT_OF_STOCK'
            if r['kind']=='OFFER_COUNT' and name=='offer_change': r['value']=1 if i<12 else 10
        cases[name]=assess_price(rows,market=m,asin='B000TEST01',as_of=end,months=n,engine=e)
    return dict(phase='3.2E',status='COMPLETE',cases=cases,live_authorized=False,purchases_enabled=False,verified_opportunities=0)

if __name__=='__main__': print(json.dumps(demo(),indent=2))
