"""Synthetic-only orchestration and dashboard. No network or database adapters."""
import json
from datetime import date
from phase31f_matching import fixtures, evaluate, AS_OF
from phase31e_history import analyse
from phase31c_marketplace import route

FILTERS={'All':None,'Candidate':{'SCREENING_CANDIDATE'},'Review required':{'REVIEW_REQUIRED'},'Rejected':{'REJECT_CONFLICT','NON_POSITIVE_SPREAD'}}

def research():
    sources, offers, history=fixtures()
    matching=evaluate(sources,offers,history,as_of=AS_OF)
    historical=analyse(history,as_of=date.fromisoformat(AS_OF[:10]))
    rows=[dict(fixture=f'Comparison {i}',**r) for i,r in enumerate(matching['results'],1)]
    if matching['pairs']!=len(rows) or sum(matching['counts'].values())!=len(rows): raise RuntimeError('INCONSISTENT_COUNTS')
    return dict(phase='3.1G',mode='SYNTHETIC_OFFLINE_ONLY',status='COMPLETE',fixture_as_of=AS_OF,counts=matching['counts'],pairs=len(rows),rows=rows,history=historical['series'],provider_routes=[route(p,m,'history','RESELLING') for p in ('synthetic','keepa') for m in ('UK','IE')],network_requests=0,paid_calls=0,database_writes=0,live_authorized=False,purchases_enabled=False,verified_opportunities=0,profitability_verified=False,demand_verified=False)

def filtered(report, decision):
    allowed=FILTERS[decision]
    return [r for r in report['rows'] if allowed is None or r['status'] in allowed]

def render_preview(st):
    r=research()
    st.warning('Synthetic rehearsal only. No live prices, verified demand or purchase recommendations. Fixed fixture date: '+r['fixture_as_of'])
    cols=st.columns(3)
    cols[0].metric('Product comparisons',r['pairs'])
    cols[1].metric('Screening candidates',r['counts'].get('SCREENING_CANDIDATE',0))
    cols[2].metric('Verified opportunities',0)
    decision=st.selectbox('Commercial decision filter',list(FILTERS),key='phase31g_decision')
    st.dataframe([{k:x[k] for k in ('fixture','source_market','target_market','status','acquisition_subtotal','minimum_delivered_price','pre_fee_same_currency_spread','target_currency','reasons')} for x in filtered(r,decision)],hide_index=True)
    st.caption('Pre-fee spread is not net profit. Blank values are unavailable or blocked.')
    for series in r['history']:
        st.write(f"{series['market']} / {series['series']}: {series['observed_months']} observed months")
        if series['monthly_medians']:
            import pandas as pd
            st.line_chart(pd.DataFrame({'value':{k:float(v) for k,v in series['monthly_medians'].items()}}))
    st.dataframe(r['provider_routes'],hide_index=True)
    st.caption('This preview recomputes fixtures locally; it does not read scheduled artifacts or production data.')

if __name__=='__main__': print(json.dumps(research(),indent=2))
