"""Conservative offline screening of mapped UK history; no commercial authorization."""
import datetime as dt
import statistics as st
import json
from pathlib import Path
from phase51c_history import assess, months, UTC, EPOCH

MIN_DAYS = 5
MAX_PRICE_RATIO = 1.5
MAX_RANK_RATIO = 3.0
MAX_OFFERS = 20


def screen(product, as_of):
    mapped = assess(product, as_of)
    rows = mapped['months']
    keys = ('price_pence','sales_rank','new_offer_count','monthly_sold_indicator')
    coverage = {k:sum(r[k]['distinct_days'] >= MIN_DAYS for r in rows) for k in keys}
    def complete(k):
        return [r[k]['median_observed'] for r in rows] if coverage[k] == 12 else None
    prices, ranks, offers, sold = map(complete, keys)
    def ratio(xs): return round(max(xs)/min(xs), 6) if xs else None
    def trend(xs): return round(st.median(xs[-3:])/st.median(xs[:3]), 6) if xs else None
    price_ratio, rank_ratio = ratio(prices), ratio(ranks)
    price_trend, rank_trend = trend(prices), trend(ranks)
    # Rolling provider monthly-sold indicators are not calendar-month unit totals.
    sold_ratio = ratio(sold)
    risks=[]
    missing=['ACTUAL_UNIT_COUNTS_UNVERIFIED','UNIQUE_SELLERS_UNVERIFIED','BUY_BOX_CONCENTRATION_UNVERIFIED','CLASSIFICATION_UNVERIFIED']
    for k in keys:
        if coverage[k] < 12: missing.append('INSUFFICIENT_'+k.upper()+'_CHANGE_POINT_COVERAGE')
    if price_ratio is not None and price_ratio > MAX_PRICE_RATIO: risks.append('OBSERVED_PRICE_VARIABILITY')
    if price_trend is not None and price_trend < .8: risks.append('OBSERVED_PRICE_DECLINE')
    if rank_ratio is not None and rank_ratio > MAX_RANK_RATIO: risks.append('OBSERVED_RANK_VARIABILITY')
    if rank_trend is not None and rank_trend > 2: risks.append('OBSERVED_RANK_DETERIORATION')
    if offers and max(offers) > MAX_OFFERS: risks.append('HIGH_OBSERVED_OFFER_COUNT')
    if sold_ratio is not None and sold_ratio > 3: risks.append('MONTHLY_SOLD_INDICATOR_VARIABILITY')
    # No unsupported seller identity, share, or seasonality claims.
    investigation = 'RISK_REVIEW' if risks else ('FURTHER_INVESTIGATION' if all(coverage[k]==12 for k in keys[:3]) else 'INSUFFICIENT_EVIDENCE')
    return dict(asin=mapped['asin'],marketplace=mapped['marketplace'],evidence_kind='SIMULATED',status='PENDING_EVIDENCE',investigation=investigation,coverage_months=coverage,minimum_distinct_observation_days=MIN_DAYS,observed_price_ratio=price_ratio,observed_rank_ratio=rank_ratio,price_last_vs_first_quarter=price_trend,rank_last_vs_first_quarter=rank_trend,peak_monthly_observed_offer_median=max(offers) if offers else None,monthly_sold_indicator_ratio=sold_ratio,actual_sales=None,unique_sellers=None,buy_box_concentration=None,seasonality_verified=False,continuous_coverage_verified=False,commercial_eligible=False,risk_flags=risks,missing_evidence=missing)


def example(as_of, risky=False):
    csv=[None]*12
    for i,base in [(1,1200),(3,2000),(11,5)]:
        csv[i]=[x for j,(a,b) in enumerate(months(as_of)) for day in (1,5,10,15,20) for x in (int((dt.datetime.combine(a,dt.time(),UTC)+dt.timedelta(days=day)-EPOCH).total_seconds()/60), (base*(4 if risky and j>=9 and i==3 else 1) if i!=11 else (30 if risky and j>=9 else base)))]
    return {'asin':'TEST000002' if risky else 'TEST000001','domainId':2,'csv':csv}


def main():
    import argparse
    p=argparse.ArgumentParser(); p.add_argument('--output',required=True); a=p.parse_args()
    now=dt.datetime(2026,12,15,tzinfo=UTC)
    report={'status':'OFFLINE_ADVANCED_ASSESSMENT_READY','products':[screen(example(now,r),now) for r in (False,True)],'provider_requests':0,'database_writes':0,'live_enabled':False,'production_ready':False}
    Path(a.output).write_text(json.dumps(report,indent=2)+'\n'); print(report['status'])
if __name__=='__main__': main()
