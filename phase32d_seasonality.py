"""Offline two-year relative rank patterns; not sales volume or purchasing advice."""
from datetime import date
from statistics import median
import json
from phase32a_quality import fixture
from phase32b_rank import analyse
from phase32c_sustained import screen, FIXTURE_LIMITS


def assess_seasonality(rows, *, market, asin, as_of, engine='RESELLING', source='synthetic'):
    context=dict(market=market,asin=asin,as_of=as_of,engine=engine,source=source)
    rank=analyse(rows,months=24,**context)
    recent=screen(rows,**context)
    result=dict(rank,phase='3.2D',mode='OFFLINE_SEASONALITY_ONLY',rank_status=rank['status'],
                recent_screen_status=recent['status'],recent_screen_candidate=recent['screening_candidate'],
                status='INSUFFICIENT_24_MONTH_EVIDENCE',pattern=None,year_on_year_rank_change_pct=None,
                paired_month_change_pct=[],peak_months_by_year=[],recurring_peak_months=[],
                peak_proxy_share_by_year=[],off_peak_qualifying_months_by_year=[],benchmark=None,
                seasonal_risk=None,seasonality_verified=False,screening_candidate=False,reasons=[])
    if rank['status']=='INSUFFICIENT_EVIDENCE':
        result['reasons']=['QUALITY_GATE_FAILED']; return result
    values=[m['median_rank'] for m in rank['monthly']]; years=[values[:12],values[12:]]
    centers=[median(y) for y in years]
    change=100*(centers[1]/centers[0]-1)
    # Relative peak = rank at most half its own year's median. Calendar alignment is exact.
    peaks=[{i for i,v in enumerate(y) if v<=c/2} for y,c in zip(years,centers)]
    shared=peaks[0]&peaks[1]; union=peaks[0]|peaks[1]
    repeat=bool(shared) and len(shared)/len(union)>=0.5
    # Inverse rank is a descriptive proxy only, not a share of sales.
    shares=[round(100*sum(1/y[i] for i in p)/sum(1/v for v in y),2) for y,p in zip(years,peaks)]
    paired=[100*(b/a-1) for a,b in zip(*years)]
    limit=FIXTURE_LIMITS.get((market,rank['rank_category'],engine)) if source=='synthetic' else None
    off=[sum(v<=limit for i,v in enumerate(y) if i not in p) for y,p in zip(years,peaks)] if limit is not None else []
    off_total=[12-len(p) for p in peaks]
    pattern='RECURRING_SEASONAL_PEAKS' if repeat else 'NON_RECURRING_PEAKS' if union else 'NO_STRONG_PEAK_PATTERN'
    result.update(pattern=pattern,year_on_year_rank_change_pct=round(change,2),paired_month_change_pct=[round(v,2) for v in paired],
                  peak_months_by_year=[[rank['monthly'][12*j+i]['month'] for i in sorted(p)] for j,p in enumerate(peaks)],
                  recurring_peak_months=[rank['monthly'][i]['month'][5:] for i in sorted(shared)],peak_proxy_share_by_year=shares,
                  off_peak_qualifying_months_by_year=off,off_peak_months_by_year=off_total,benchmark=limit,
                  seasonal_risk='ELEVATED' if union else 'NO_STRONG_PEAK_DETECTED')
    if change>=25 and sum(v>=25 for v in paired)>=8:
        result.update(status='REJECT_LONG_TERM_DETERIORATION',reasons=['YEAR_ON_YEAR_DETERIORATION']); return result
    if repeat:
        result.update(status='REVIEW_RECURRING_SEASONALITY',reasons=['RECURRING_RELATIVE_RANK_PEAKS']); return result
    if union:
        result.update(status='REVIEW_NON_RECURRING_PEAKS',reasons=['NON_RECURRING_RELATIVE_RANK_PEAKS']); return result
    if rank['status']!='RELATIVE_INDICATOR_READY':
        result.update(status='REVIEW_VOLATILITY',reasons=['VOLATILITY_OR_EXTREMES']); return result
    if limit is None:
        result.update(status='REVIEW_UNCALIBRATED',reasons=['NO_CALIBRATED_CATEGORY_BENCHMARK']); return result
    if not recent['screening_candidate'] or any(n<10 for n in off):
        result.update(status='REVIEW_OR_REJECT_UPSTREAM',reasons=['TWELVE_MONTH_SCREEN_OR_PRIOR_YEAR_WEAKNESS']); return result
    result.update(status='SYNTHETIC_24_MONTH_SCREENING_CANDIDATE',screening_candidate=True)
    return result


def demo():
    end=date(2026,11,28); cases={}
    specs=[('stable',[3000]*24,'UK','RESELLING',True,'synthetic'),
           ('seasonal',([1000,1000]+[7000]*10)*2,'IE','FBA_LAUNCH',True,'synthetic'),
           ('temporary',[3000]*5+[100]+[3000]*18,'UK','RESELLING',True,'synthetic'),
           ('declining',[2000]*12+[6000]*12,'UK','RESELLING',True,'synthetic'),
           ('improving',[4000]*12+[3000]*12,'IE','RESELLING',True,'synthetic'),
           ('weak',[20000]*24,'UK','FBA_LAUNCH',True,'synthetic'),
           ('sparse',[3000]*24,'UK','RESELLING',False,'synthetic'),
           ('uncalibrated',[3000]*24,'UK','RESELLING',True,'normalized_fixture')]
    for name,values,market,engine,dense,source in specs:
        rows=fixture(end,24,dense,market); mapping=dict(zip(sorted({r['date'][:7] for r in rows}),values))
        for r in rows:
            if r['kind']=='SALES_RANK': r['value']=mapping[r['date'][:7]]
        cases[name]=assess_seasonality(rows,market=market,asin='B000TEST01',as_of=end,engine=engine,source=source)
    return dict(phase='3.2D',status='COMPLETE',cases=cases,live_authorized=False,purchases_enabled=False,verified_opportunities=0)

if __name__=='__main__': print(json.dumps(demo(),indent=2))
