"""Offline historical assessment. Scores are heuristic, never probabilities or purchase advice."""
from datetime import date
import json
from phase32e_price import assess_price
from phase32c_sustained import screen
from phase32d_seasonality import assess_seasonality
from phase32a_quality import fixture

WEIGHTS={'quality':20,'sustained':25,'rank':15,'seasonality':15,'price':15,'availability':5,'offers':5}

def assess_risk(rows, *, market, asin, as_of, months=12, engine='RESELLING', source='synthetic'):
    ctx=dict(market=market,asin=asin,as_of=as_of,engine=engine,source=source)
    p=assess_price(rows,months=months,**ctx)
    c=screen(rows,**ctx)
    d=assess_seasonality(rows,**ctx) if months==24 else None
    stages={'quality':p['quality_status'],'rank':c['rank_status'],'sustained':c['status'],'seasonality':d['status'] if d else 'NOT_ASSESSED','price':p['status']}
    result=dict(phase='3.2F',mode='OFFLINE_HEURISTIC_ONLY',market=market,asin=p['asin'],engine=engine,source=source,months=months,stages=stages,weights=WEIGHTS.copy(),components={k:None for k in WEIGHTS},historical_score=None,evidence_confidence='INSUFFICIENT',risk='UNKNOWN',status='BLOCKED_INSUFFICIENT_EVIDENCE',reasons=[],screening_candidate=False,conservative_price=None,currency=p['currency'],live_authorized=False,purchases_enabled=False,network_requests=0,paid_calls=0,database_writes=0,verified_opportunities=0,demand_verified=False,profitability_verified=False,sales_volume_verified=False,provider_origin_authenticated=False,category_calibrated=False)
    rejects=[f'{k}:{v}' for k,v in stages.items() if v.startswith('REJECT_')]
    if p['quality_status']!='STRUCTURAL_QUALITY_PASS' or c['status']=='INSUFFICIENT_EVIDENCE' or (d and d['status']=='INSUFFICIENT_24_MONTH_EVIDENCE'):
        result['reasons']=['QUALITY_GATE_FAILED']+rejects
        return result
    # A rejected recent window stays rejected even if a later stage only reports review.
    reasons=rejects+list(c['reasons'])+(list(d['reasons']) if d else ['24_MONTH_SEASONALITY_NOT_ASSESSED'])+list(p['reasons'])
    s=result['components']; s['quality']=20*p['quality_score']/100
    if c['relative_screen_score'] is not None: s['sustained']=25*c['relative_screen_score']/100
    s['rank']=15 if c['rank_status']=='RELATIVE_INDICATOR_READY' and c['trend']!='DETERIORATING' else 0
    if d: s['seasonality']=15 if d['screening_candidate'] else 0
    s['price']=0 if any(x in p['reasons'] for x in ('PRICE_DETERIORATION','PRICE_VOLATILITY')) else 15
    s['availability']=0 if any(x in p['reasons'] for x in ('LOW_OBSERVED_AVAILABILITY','REPEATED_STOCKOUT_SAMPLES','WEAK_AVAILABILITY_MONTH','UNKNOWN_AVAILABILITY')) else 5
    s['offers']=0 if any(x in p['reasons'] for x in ('ZERO_OFFER_MONTH','OFFER_COUNT_VOLATILITY')) else 5
    score=round(sum(v for v in s.values() if v is not None),2)
    result.update(historical_score=score,evidence_confidence='STRUCTURAL_ONLY_24_MONTHS' if months==24 else 'STRUCTURAL_ONLY_12_MONTHS',conservative_price=p['price']['conservative_reference'],reasons=list(dict.fromkeys(reasons)))
    if rejects:
        result.update(status='REJECT_UPSTREAM_OR_PRICE',risk='HIGH')
    elif source!='synthetic' or not c['screening_candidate'] or (d and not d['screening_candidate']) or not p['screening_candidate'] or score<70:
        result.update(status='REVIEW_REQUIRED',risk='ELEVATED')
    elif months==12:
        result.update(status='PROVISIONAL_12_MONTH_CANDIDATE',risk='UNASSESSED_SEASONALITY',screening_candidate=True)
    else:
        result.update(status='SYNTHETIC_24_MONTH_CANDIDATE',risk='NO_FLAGGED_HISTORICAL_RISK',screening_candidate=True)
    return result

def demo():
    end=date(2026,11,28); cases={}
    for name,n,m,e in [('stable',12,'UK','RESELLING'),('stable24',24,'IE','FBA_LAUNCH'),('weak',24,'UK','RESELLING'),('declining_price',12,'UK','FBA_LAUNCH'),('seasonal',24,'IE','RESELLING'),('stockout',24,'IE','FBA_LAUNCH'),('sparse',12,'UK','RESELLING'),('uncalibrated',12,'UK','RESELLING')]:
        rows=fixture(end,n,name!='sparse',m); ix={k:i for i,k in enumerate(sorted({r['date'][:7] for r in rows}))}
        for r in rows:
            i=ix[r['date'][:7]]
            if r['kind']=='SALES_RANK' and name=='weak': r['value']=20000
            if r['kind']=='SALES_RANK' and name=='seasonal': r['value']=1000 if i%12<2 else 7000
            if r['kind']=='PRICE' and name=='declining_price': r['value']=str(30-i)
            if r['kind']=='AVAILABILITY' and name=='stockout' and i in (4,5): r['value']='OUT_OF_STOCK'
        cases[name]=assess_risk(rows,market=m,asin='B000TEST01',as_of=end,months=n,engine=e,source='normalized_fixture' if name=='uncalibrated' else 'synthetic')
    return dict(phase='3.2F',status='COMPLETE',cases=cases,live_authorized=False,purchases_enabled=False,verified_opportunities=0)

if __name__=='__main__': print(json.dumps(demo(),indent=2))
