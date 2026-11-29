"""Offline relative rank indicators. No sales estimates or commercial approval."""
from collections import defaultdict
from datetime import date
from statistics import median
import json
from phase32a_quality import assess, fixture


def analyse(rows, *, market, asin, as_of, months=12, engine='RESELLING', source='synthetic'):
    quality=assess(rows, market=market, asin=asin, as_of=as_of, months=months, engine=engine, source=source)
    result=dict(phase='3.2B', mode='OFFLINE_RANK_ONLY', market=market, asin=quality['asin'], engine=engine, source=source, quality_status=quality['quality_status'], quality_reasons=quality['reasons'], rank_category=None, monthly=[], trend=None, volatility=None, trend_change_pct=None, anomalous_months=[], status='INSUFFICIENT_EVIDENCE', category_calibrated=False, demand_verified=False, sales_volume_verified=False, provider_origin_authenticated=False, profitability_verified=False, live_authorized=False, purchases_enabled=False, network_requests=0, paid_calls=0, database_writes=0, verified_opportunities=0)
    if quality['quality_status']!='STRUCTURAL_QUALITY_PASS': return result
    # Quality gate already rejects invalid or conflicting days. Deduplicate by date.
    daily={r['date']:r for r in rows if r['kind']=='SALES_RANK' and r['date'][:7] in quality['window']}
    groups=defaultdict(list)
    for r in daily.values(): groups[r['date'][:7]].append(r['value'])
    monthly=[dict(month=m, median_rank=median(groups[m]), observation_days=len(groups[m])) for m in quality['window']]
    ranks=[r['median_rank'] for r in monthly]
    first,last=median(ranks[:3]),median(ranks[-3:]); center=median(ranks)
    change=100*(last/first-1)
    # Median absolute successive proportional movement, symmetric in direction.
    volatility=100*median(max(a,b)/min(a,b)-1 for a,b in zip(ranks,ranks[1:]))
    anomalies=[quality['window'][i] for i,v in enumerate(ranks) if max(v,center)/min(v,center)>=3]
    trend='IMPROVING' if change<=-20 else 'DETERIORATING' if change>=25 else 'STABLE'
    result.update(rank_category=next(iter(daily.values()))['rank_category'], monthly=monthly, trend=trend, volatility=round(volatility,2), trend_change_pct=round(change,2), anomalous_months=anomalies, status='REVIEW_VOLATILITY_OR_EXTREMES' if volatility>=50 or anomalies else 'RELATIVE_INDICATOR_READY')
    return result


def demo():
    end=date(2026,11,28); cases={}
    for name,market,engine,values,dense in [('stable','UK','RESELLING',[3000]*12,True),('improving','UK','RESELLING',list(range(9000,2999,-500))[:12],True),('deteriorating','IE','FBA_LAUNCH',list(range(1500,7501,500))[:12],True),('spike','UK','FBA_LAUNCH',[3000]*5+[100]+[3000]*6,True),('sparse','UK','RESELLING',[3000]*12,False)]:
        rows=fixture(end,12,dense,market); months=sorted({r['date'][:7] for r in rows}); mapping=dict(zip(months,values))
        for r in rows:
            if r['kind']=='SALES_RANK': r['value']=mapping[r['date'][:7]]
        cases[name]=analyse(rows,market=market,asin='B000TEST01',as_of=end,engine=engine)
    return dict(phase='3.2B',status='COMPLETE',cases=cases)

if __name__=='__main__': print(json.dumps(demo(),indent=2))
