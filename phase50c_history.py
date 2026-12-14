"""Offline historical evidence contract; no provider connection or commercial authorization."""
import argparse, datetime as dt, hashlib, json, statistics
from pathlib import Path
from phase50b_discovery import run
from phase44b_opportunities import months

POLICY = dict(minimum_monthly_units=10, maximum_sellers=20, maximum_peak_month_share=0.25, maximum_price_ratio=1.5, maximum_seller_age_days=7)

def integer(v, minimum=0):
    if type(v) is not int or not minimum <= v <= 10000000:
        raise ValueError('Invalid integer evidence')
    return v

def assess(candidate, evidence, as_of):
    out=dict(asin=candidate['asin'], title=candidate['title'], discovery_status=candidate['status'], evidence_kind='SIMULATED', metrics={}, missing=[], reasons=[], verified_opportunity=False)
    if candidate['status']!='DISCOVERY_CANDIDATE':
        out['status']='NOT_ELIGIBLE_FOR_HISTORY'; return out
    if evidence is None:
        out.update(status='PENDING_EVIDENCE', missing=['historical evidence']); return out
    if evidence.get('evidence_kind')!='SIMULATED' or evidence.get('currency')!='GBP':
        raise ValueError('Only simulated GBP evidence accepted')
    expected=set(months(as_of)); rows=evidence.get('months',{})
    if not isinstance(rows,dict) or not set(rows)<=expected: raise ValueError('Invalid history periods')
    basis=evidence.get('demand_basis')
    if basis not in ('UNIT_COUNTS','ESTIMATED_UNITS','SALES_RANK_PROXY'): raise ValueError('Invalid demand basis')
    out['demand_basis']=basis
    units=[]; ranks=[]; prices=[]
    for row in rows.values():
        if not isinstance(row,dict): raise ValueError('Invalid month')
        for k, arr, low in [('units',units,0),('median_rank',ranks,1),('median_price_pence',prices,1)]:
            v=row.get(k)
            if v is not None: arr.append(integer(v,low))
        if basis=='SALES_RANK_PROXY' and row.get('units') is not None: raise ValueError('Rank cannot be represented as sales')
    m=out['metrics']; missing=out['missing']; reasons=out['reasons']
    m['months_present']=len(rows); m['unit_months']=len(units); m['rank_months']=len(ranks); m['price_months']=len(prices)
    m['minimum_monthly_units']=None; m['peak_month_share']=None; m['price_ratio']=None; m['median_sales_rank']=None; m['seller_count']=None
    if len(ranks)==12: m['median_sales_rank']=statistics.median(ranks)
    if basis!='UNIT_COUNTS': missing.append('Observed unit-count evidence; estimates and ranks are not actual sales')
    if len(units)!=12: missing.append('12 complete monthly unit counts')
    elif basis=='UNIT_COUNTS':
        m['minimum_monthly_units']=min(units)
        m['peak_month_share']=round(max(units)/sum(units),6) if sum(units) else None
        if min(units)<POLICY['minimum_monthly_units']: reasons.append('Minimum monthly demand not met')
        if sum(units) and max(units)*4>sum(units): reasons.append('Peak month concentration exceeds threshold')
    if len(prices)!=12: missing.append('12 monthly median prices')
    else:
        m['price_ratio']=round(max(prices)/min(prices),6)
        if max(prices)*2>min(prices)*3: reasons.append('Price variability exceeds threshold')
    sellers=evidence.get('seller_count'); observed=evidence.get('seller_as_of')
    if sellers is not None: integer(sellers)
    if sellers is None or observed is None: missing.append('Dated seller count')
    else:
        age=(dt.date.fromisoformat(as_of)-dt.date.fromisoformat(observed)).days
        if age<0: raise ValueError('Future seller observation')
        if age>POLICY['maximum_seller_age_days']: missing.append('Fresh seller count')
        else:
            m['seller_count']=sellers
            if sellers>POLICY['maximum_sellers']: reasons.append('Seller count exceeds threshold')
            if sellers==0: missing.append('Active seller evidence')
    out['status']='SIMULATED_REJECTED' if reasons else 'PENDING_EVIDENCE' if missing else 'SIMULATED_HISTORY_SCREEN_PASSED'
    return out

def build(feed, history):
    discovery=run('offline',feed,{})
    if discovery['status']!='OFFLINE_DISCOVERY_READY': raise ValueError('Invalid discovery')
    if history.get('schema')!='phase50c-history-v1' or history.get('marketplace')!='Amazon UK' or history.get('mode')!='SYNTHETIC_OFFLINE_ONLY': raise ValueError('Unsupported history contract')
    as_of=history['as_of']; months(as_of)
    evidence=history['products']; ids={p['asin'] for p in discovery['products']}
    if not isinstance(evidence,dict) or not set(evidence)<=ids: raise ValueError('Unknown product history')
    rows=[assess(p,evidence.get(p['asin']),as_of) for p in discovery['products']]
    return dict(phase='5.0C',status='OFFLINE_HISTORY_READY',mode='SYNTHETIC_OFFLINE_ONLY',marketplace='Amazon UK',as_of=as_of,expected_months=months(as_of),policy=POLICY,products=rows,counts={s:sum(p['status']==s for p in rows) for s in ('SIMULATED_HISTORY_SCREEN_PASSED','SIMULATED_REJECTED','PENDING_EVIDENCE','NOT_ELIGIBLE_FOR_HISTORY')},discovery_sha256=discovery['source_sha256'],network_requests=0,paid_calls=0,database_writes=0,emails_sent=0,orders_placed=0,verified_live_opportunities=0,live_authorized=False,purchases_enabled=False,commercial_reporting_enabled=False,production_ready=False,remaining_gates=['AUTHORIZED_HISTORY_PROVIDER','PROVIDER_SPECIFIC_MAPPING','OBSERVATION_COVERAGE_VALIDATION','LIVE_THRESHOLD_CALIBRATION','DURABLE_STORAGE','SCHEDULER_COMMISSIONING'])

def main():
    p=argparse.ArgumentParser(); p.add_argument('--feed',type=Path,default=Path('fixtures/phase50b/feed.json')); p.add_argument('--history',type=Path,default=Path('fixtures/phase50c/history.json')); p.add_argument('--output',type=Path,required=True); a=p.parse_args()
    raw=a.history.read_bytes(); report=build(a.feed,json.loads(raw)); report['history_sha256']=hashlib.sha256(raw).hexdigest(); a.output.parent.mkdir(parents=True,exist_ok=True); a.output.write_text(json.dumps(report,indent=2)+'\n'); print(report['status'])
if __name__=='__main__': main()
