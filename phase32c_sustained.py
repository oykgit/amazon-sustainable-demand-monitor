"""Offline sustained relative demand screening; no live access or sales estimates."""
from datetime import date
from statistics import median
import json
from phase32b_rank import analyse
from phase32a_quality import fixture

# Explicitly synthetic benchmark, never a production category calibration.
FIXTURE_LIMITS = {('UK','fixture_category','RESELLING'):5000,
                  ('UK','fixture_category','FBA_LAUNCH'):4000,
                  ('IE','fixture_category','RESELLING'):4500,
                  ('IE','fixture_category','FBA_LAUNCH'):3500}


def screen(rows, *, market, asin, as_of, engine='RESELLING', source='synthetic'):
    rank = analyse(rows, market=market, asin=asin, as_of=as_of, months=12, engine=engine, source=source)
    result = dict(rank, phase='3.2C', mode='OFFLINE_SUSTAINED_SCREEN', rank_status=rank['status'],
                  status='INSUFFICIENT_EVIDENCE', reasons=[], benchmark=None,
                  benchmark_provenance=None, qualifying_months=None, longest_weak_run=None,
                  relative_screen_score=None, monthly_screen=[], screening_candidate=False)
    if rank['status']=='INSUFFICIENT_EVIDENCE':
        result['reasons']=['QUALITY_GATE_FAILED']; return result
    if rank['trend']=='DETERIORATING':
        result.update(status='REJECT_DETERIORATING', reasons=['DETERIORATING_RANK']); return result
    if rank['status']!='RELATIVE_INDICATOR_READY':
        result.update(status='REVIEW_REQUIRED', reasons=['VOLATILITY_OR_EXTREMES']); return result
    limit=FIXTURE_LIMITS.get((market,rank['rank_category'],engine)) if source=='synthetic' else None
    if limit is None:
        result.update(status='REVIEW_REQUIRED', reasons=['NO_CALIBRATED_CATEGORY_BENCHMARK']); return result
    monthly=[dict(m, qualifies=m['median_rank']<=limit) for m in rank['monthly']]
    flags=[m['qualifies'] for m in monthly]
    run=longest=0
    for flag in flags:
        run=0 if flag else run+1; longest=max(longest,run)
    n=sum(flags)
    result.update(benchmark=limit, benchmark_provenance='SYNTHETIC_TEST_ONLY', qualifying_months=n,
                  longest_weak_run=longest, relative_screen_score=round(100*n/12,2), monthly_screen=monthly)
    if n<=3:
        result.update(status='REJECT_PERSISTENT_WEAKNESS',reasons=['FEW_QUALIFYING_MONTHS'])
    elif n<10 or longest>1 or not all(flags[-2:]):
        result.update(status='REVIEW_REQUIRED',reasons=[k for k,v in [('FEWER_THAN_TEN_QUALIFYING_MONTHS',n<10),('CONSECUTIVE_WEAK_MONTHS',longest>1),('RECENT_WEAKNESS',not all(flags[-2:]))] if v])
    else:
        result.update(status='SYNTHETIC_SCREENING_CANDIDATE',screening_candidate=True)
    return result


def demo():
    end=date(2026,11,28); cases={}
    specs=[('stable','UK','RESELLING',[3000]*12,True,'synthetic'),
           ('improving','IE','FBA_LAUNCH',[5000,4500]+[3000]*10,True,'synthetic'),
           ('weak','UK','RESELLING',[20000]*12,True,'synthetic'),
           ('declining','IE','FBA_LAUNCH',[1500+i*500 for i in range(12)],True,'synthetic'),
           ('spike','UK','RESELLING',[3000]*5+[100]+[3000]*6,True,'synthetic'),
           ('intermittent','UK','RESELLING',[6000,6000,3000,3000,6000,6000,3000,3000,3000,3000,3000,3000],True,'synthetic'),
           ('sparse','UK','RESELLING',[3000]*12,False,'synthetic'),
           ('uncalibrated','UK','RESELLING',[3000]*12,True,'normalized_fixture')]
    for name,market,engine,values,dense,source in specs:
        rows=fixture(end,12,dense,market); mapping=dict(zip(sorted({r['date'][:7] for r in rows}),values))
        for r in rows:
            if r['kind']=='SALES_RANK': r['value']=mapping[r['date'][:7]]
        cases[name]=screen(rows,market=market,asin='B000TEST01',as_of=end,engine=engine,source=source)
    return dict(phase='3.2C',status='COMPLETE',cases=cases, verified_opportunities=0,live_authorized=False,purchases_enabled=False)

if __name__=='__main__': print(json.dumps(demo(),indent=2))
