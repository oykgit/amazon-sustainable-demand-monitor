"""Synthetic historical assessment dashboard; no provider, storage or purchase transport."""
import json
from collections import Counter
from datetime import date
from phase32f_scoring import demo, WEIGHTS
from phase32a_quality import fixture
from phase32b_rank import analyse
from phase32e_price import assess_price
from phase32d_seasonality import assess_seasonality

AS_OF=date(2026,11,28)
DECISIONS={'SYNTHETIC_24_MONTH_CANDIDATE':'Candidate','PROVISIONAL_12_MONTH_CANDIDATE':'Provisional','REVIEW_REQUIRED':'Review','REJECT_UPSTREAM_OR_PRICE':'Rejected','BLOCKED_INSUFFICIENT_EVIDENCE':'Blocked'}
ZERO=('network_requests','paid_calls','database_writes','verified_opportunities')
FALSE=('live_authorized','purchases_enabled','demand_verified','profitability_verified','sales_volume_verified','provider_origin_authenticated','category_calibrated')

def research():
    report=demo(); rows=[]
    for name,r in report['cases'].items():
        if any(type(r.get(k)) is not int or r[k]!=0 for k in ZERO) or any(r.get(k) is not False for k in FALSE):
            raise RuntimeError('Unsafe upstream report')
        decision=DECISIONS[r['status']]
        if r['screening_candidate'] != (decision in ('Candidate','Provisional')): raise RuntimeError('Inconsistent decision')
        score=r['historical_score']; components=r['components']
        if set(components)!=set(WEIGHTS) or any(v is not None and not 0<=v<=WEIGHTS[k] for k,v in components.items()): raise RuntimeError('Invalid components')
        if score is not None and (score!=round(sum(v or 0 for v in components.values()),2) or not 0<=score<=(85 if r['months']==12 else 100)): raise RuntimeError('Invalid score')
        if (score is None)!=(decision=='Blocked'): raise RuntimeError('Invalid blocked score')
        # Reconstruct the exact Phase 3.2F demonstration inputs for detailed charts.
        data=fixture(AS_OF,r['months'],name!='sparse',r['market']); ix={m:i for i,m in enumerate(sorted({x['date'][:7] for x in data}))}
        for x in data:
            i=ix[x['date'][:7]]
            if x['kind']=='SALES_RANK' and name=='weak': x['value']=20000
            if x['kind']=='SALES_RANK' and name=='seasonal': x['value']=1000 if i%12<2 else 7000
            if x['kind']=='PRICE' and name=='declining_price': x['value']=str(30-i)
            if x['kind']=='AVAILABILITY' and name=='stockout' and i in (4,5): x['value']='OUT_OF_STOCK'
        ctx=dict(market=r['market'],asin=r['asin'],as_of=AS_OF,engine=r['engine'],source=r['source'])
        rank=analyse(data,months=r['months'],**ctx); price=assess_price(data,months=r['months'],**ctx)
        season=assess_seasonality(data,**ctx) if r['months']==24 else None
        if price['status']!=r['stages']['price'] or (price['price'] and price['price']['conservative_reference']!=r['conservative_price']) or (season and season['status']!=r['stages']['seasonality']): raise RuntimeError('Chart evidence mismatch')
        rows.append(dict(r,scenario=name,decision=decision,rank_history=rank['monthly'],price_history=price['price']['monthly'] if price['price'] else [],availability_history=price['availability']['monthly'] if price['availability'] else [],seasonal_pattern=season['pattern'] if season else None,recurring_peak_months=season['recurring_peak_months'] if season else []))
    order={'Candidate':0,'Provisional':1,'Review':2,'Rejected':3,'Blocked':4}
    rows.sort(key=lambda r:(order[r['decision']],-(r['historical_score'] or 0),r['scenario']))
    return dict(phase='3.2G',mode='SYNTHETIC_OFFLINE_ONLY',status='COMPLETE',fixture_as_of=AS_OF.isoformat(),rows=rows,counts=dict(Counter(r['decision'] for r in rows)),assessed=len(rows),**{k:0 for k in ZERO},**{k:False for k in FALSE})

def filtered(report,decision='All',market='All',engine='All'):
    if decision not in ('All',*DECISIONS.values()) or market not in ('All','UK','IE') or engine not in ('All','RESELLING','FBA_LAUNCH'): raise ValueError('Invalid filter')
    return [r for r in report['rows'] if (decision=='All' or r['decision']==decision) and (market=='All' or r['market']==market) and (engine=='All' or r['engine']==engine)]

def render_preview(st):
    import pandas as pd
    r=research()
    st.warning('Synthetic historical assessment only. No verified demand, sales volume, profitability or purchasing advice. Fixture date: '+r['fixture_as_of'])
    cols=st.columns(4)
    for c,label,value in zip(cols,['Scenarios','Candidates','Provisional','Verified opportunities'],[r['assessed'],r['counts'].get('Candidate',0),r['counts'].get('Provisional',0),0]): c.metric(label,value)
    decision=st.selectbox('Historical decision',['All',*DECISIONS.values()],key='phase32g_decision')
    market=st.selectbox('Historical marketplace',['All','UK','IE'],key='phase32g_market')
    engine=st.selectbox('Historical engine',['All','RESELLING','FBA_LAUNCH'],key='phase32g_engine')
    rows=filtered(r,decision,market,engine)
    st.dataframe(pd.DataFrame([{k:x[k] for k in ('scenario','market','engine','months','historical_score','decision','risk','evidence_confidence','conservative_price','currency')} for x in rows]),hide_index=True)
    if not rows:
        st.info('No matching scenarios.'); return
    name=st.selectbox('Historical scenario details',[x['scenario'] for x in rows],key='phase32g_scenario')
    x=next(x for x in rows if x['scenario']==name)
    st.write('Decision:',x['status']); st.write('Reasons:',x['reasons']); st.write('Upstream stages:',x['stages'])
    st.dataframe([dict(component=k,points=v,maximum=WEIGHTS[k]) for k,v in x['components'].items()],hide_index=True)
    if x['rank_history']:
        st.caption('Monthly median relative rank (lower is better within category; not units sold).')
        st.line_chart(pd.DataFrame(x['rank_history']).set_index('month')['median_rank'])
        st.caption('Monthly median selling price ('+x['currency']+'); observation based.')
        st.line_chart(pd.DataFrame(x['price_history']).assign(median=lambda d:d['median'].astype(float)).set_index('month')['median'])
        st.caption('Observed in-stock percentage; not continuous availability.')
        st.line_chart(pd.DataFrame(x['availability_history']).set_index('month')['observed_in_stock_pct'])
    st.write('Seasonal pattern:',x['seasonal_pattern'] or 'Not assessed / unavailable', 'Recurring peak months:',x['recurring_peak_months'])
    st.caption('This preview recomputes fixed fixtures. It does not retrieve scheduled artifacts, send email or use live data.')

if __name__=='__main__': print(json.dumps(research(),indent=2,allow_nan=False))
