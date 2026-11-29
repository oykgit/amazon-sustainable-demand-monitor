"""Synthetic profitability scoring; no external collection, writes or purchase advice."""
import json
from collections import Counter
from decimal import Decimal as D, ROUND_HALF_UP
from phase34f_capital import assess as capital, policy_for, SAFETY, KEYS
from phase34d_metrics import assess as metrics, policy_fixture
from phase34e_stress import assess as stress
from phase34c_operating import inputs

SAFETY={**SAFETY,'profitability_score_calibrated':False}
WEIGHTS=dict(contribution=20,margin=15,investment_return=15,stress=20,capital=20,turnover=10)
ORDER={'Candidate':0,'Review':1,'Rejected':2}
SCENARIOS=[('irish_amazon','IE','RESELLING','AMAZON',{}),('uk_fba','UK','FBA_LAUNCH','AMAZON',{}),('irish_ebay','IE','RESELLING','EBAY',{}),('slow_sales','IE','RESELLING','AMAZON',{'daily_orders':1,'horizon_days':60}),('long_payout','IE','RESELLING','AMAZON',{'payout_days':60}),('missing_payout','IE','RESELLING','AMAZON',{'payout_days':None}),('zero_sales','IE','RESELLING','AMAZON',{'daily_orders':0})]

def number(v):
    if v is None:return None
    if isinstance(v,bool):raise ValueError('INVALID_NUMBER')
    n=D(str(v))
    if not n.is_finite():raise ValueError('INVALID_NUMBER')
    return n

def points(v,target,weight):
    n=number(v)
    if n is None:return None
    return int((max(D(0),min(D(1),n/D(target)))*weight).quantize(D('1'),rounding=ROUND_HALF_UP))

def safe(r):
    for k,v in SAFETY.items():
        if k=='profitability_score_calibrated' and k not in r:continue
        if k in r and (type(r[k]) is not type(v) or r[k]!=v):raise ValueError('UNSAFE_REPORT:'+k)
    for k in ('network_requests','paid_calls','database_writes','verified_opportunities','live_authorized','purchases_enabled','production_ready'):
        if k not in r or type(r[k]) is not type(SAFETY[k]) or r[k]!=SAFETY[k]:raise ValueError('UNSAFE_REPORT:'+k)

def index(rows):
    out={}
    for r in rows:
        safe(r); key=tuple(r[k] for k in KEYS)
        if key in out:raise ValueError('DUPLICATE_ASSESSMENT')
        out[key]=r
    return out

def combine(m,s,c):
    for r,phase in ((m,'3.4D'),(s,'3.4E'),(c,'3.4F')):
        safe(r)
        if r['phase']!=phase or r['mode']!='SYNTHETIC_OFFLINE_ONLY' or any(r[k]!=c[k] for k in ('market','engine','currency')):raise ValueError('REPORT_SCOPE_MISMATCH')
    mi=index(m['rows']); ci=index(c['rows']); si=index(s['summary']); scenarios={k:index(v['rows']) for k,v in s['scenarios'].items()}
    if len(scenarios)!=10 or not {'moderate','severe'}<=scenarios.keys() or any(set(x)!=set(mi) for x in [ci,si,*scenarios.values()]):raise ValueError('ASSESSMENT_SCOPE_MISMATCH')
    result=[]
    for k,b in mi.items():
        a=ci[k]; q=si[k]; tests=[x[k] for x in scenarios.values()]; sim=a['simulation']; cash=a['cash_inputs']; flags=[]
        allowed=[('Synthetic metrics candidate',b['decision']),('Synthetic stress candidate',q['decision']),('Synthetic capital candidate',a['decision'])]
        if any(v not in (good,'Review','Rejected') for good,v in allowed) or any(t['decision'] not in ('Synthetic stress candidate','Review','Rejected') for t in tests):raise ValueError('INVALID_DECISION')
        worst='Rejected' if any(t['decision']=='Rejected' for t in tests) else 'Review' if any(t['decision']=='Review' for t in tests) else 'Synthetic stress candidate'
        if worst!=q['decision'] or a['stress_decision']!=q['decision']:raise ValueError('STRESS_DECISION_MISMATCH')
        stress_complete=all(t['stressed_contribution'] is not None and t['stressed_earnings'] is not None and t['stressed_upfront_eur'] is not None for t in tests)
        stress_points=points(sum(t['decision']=='Synthetic stress candidate' for t in tests),len(tests),20) if stress_complete else None
        cap_points=turn_points=None
        if sim is not None and cash is not None:
            peak=number(sim['peak_cash_committed_eur']); available=number(cash['available_eur']); gap=number(sim['peak_funding_gap_eur']); sell=number(sim['sell_through_percent']); recovery=sim['sustained_cash_recovery_day']
            if peak<0 or available<0 or gap<0 or gap!=max(D(0),peak-available) or not 0<=sell<=100:raise ValueError('INVALID_CAPITAL_METRICS')
            if gap>0:flags.append('WORKING_CAPITAL_SHORTFALL')
            if not sim['completed_cycle']:flags.append('INCOMPLETE_CAPITAL_CYCLE')
            cap_points=0 if gap>0 or not sim['completed_cycle'] else points(available-peak,available or D(1),20)
            turn_points=points(sell,100,10) if recovery is not None and recovery<=c['capital_policy']['maximum_recovery_days'] else 0
        components=dict(contribution=points(b['contribution_per_order'],8,20),margin=points(b['margin_percent'],35,15),investment_return=points(b['earnings_to_initial_cash_percent'],100,15),stress=stress_points,capital=cap_points,turnover=turn_points)
        coverage=sum(WEIGHTS[x] for x,v in components.items() if v is not None); score=sum(v or 0 for v in components.values()) if coverage else None
        if coverage<100:flags.append('INCOMPLETE_SCORE_COMPONENTS')
        if score is not None and score<70:flags.append('BELOW_PROVISIONAL_SCORE_THRESHOLD')
        reject=any(v=='Rejected' for _,v in allowed) or 'WORKING_CAPITAL_SHORTFALL' in flags
        decision='Rejected' if reject else 'Review' if flags or any(v!=good for good,v in allowed) else 'Candidate'
        reasons=sorted(set(b['reasons']+a['reasons']+flags+[r for t in tests for r in t['reasons']]))
        result.append(dict(**{x:b[x] for x in KEYS},engine=c['engine'],decision=decision,score=score,component_coverage_points=coverage,components=components,reasons=reasons,metrics_decision=b['decision'],stress_decision=q['decision'],capital_decision=a['decision'],contribution_per_order=b['contribution_per_order'],margin_percent=b['margin_percent'],conditional_return_percent=b['earnings_to_initial_cash_percent'],scenario_earnings=b['scenario_earnings_before_income_tax'],break_even_item_price=b['break_even_item_price'],moderate_earnings=scenarios['moderate'][k]['stressed_earnings'],severe_earnings=scenarios['severe'][k]['stressed_earnings'],peak_cash_eur=sim['peak_cash_committed_eur'] if sim else None,funding_gap_eur=sim['peak_funding_gap_eur'] if sim else None,available_eur=cash['available_eur'] if cash else None,sell_through_percent=sim['sell_through_percent'] if sim else None,recovery_day=sim['sustained_cash_recovery_day'] if sim else None,**SAFETY))
    return result

def research():
    rows=[]; cache={}
    for name,market,engine,channel,changes in SCENARIOS:
        key=(market,engine,channel)
        if key not in cache:
            r,ctx=inputs(*key); p=policy_fixture(ctx); cache[key]=(r,ctx,p,metrics(r,policy=p,**ctx),stress(r,policy=p,**ctx))
        r,ctx,p,m,s=cache[key]; c=capital(r,policy=p,capital_policy=dict(policy_for(ctx),**changes),**ctx)
        rows.extend(dict(x,scenario=name) for x in combine(m,s,c))
    rows.sort(key=lambda x:(ORDER[x['decision']],-(x['score'] or 0),x['scenario'],x['supplier_ref'],x['offer_ref'],x['method']))
    return dict(phase='3.4G',mode='SYNTHETIC_OFFLINE_ONLY',weights=WEIGHTS,assessed=len(rows),counts=dict(Counter(x['decision'] for x in rows)),rows=rows,**SAFETY)

def filtered(report,decision='All',market='All',engine='All',scenario='All',method='All'):
    filters=dict(decision=decision,market=market,engine=engine,scenario=scenario,method=method)
    for k,v in filters.items():
        if v not in {'decision':('All',*ORDER),'market':('All','IE','UK'),'engine':('All','RESELLING','FBA_LAUNCH'),'scenario':('All',*(x[0] for x in SCENARIOS)),'method':('All','FBA','FBM')}[k]:raise ValueError('INVALID_FILTER')
    return [r for r in report['rows'] if all(v=='All' or r[k]==v for k,v in filters.items())]

def render_preview(st):
    import pandas as pd
    r=st.cache_data(show_spinner=False)(research)()
    st.warning('Synthetic profitability rehearsal only. No verified market prices, profits, ROI or purchase recommendations.')
    for col,label,value in zip(st.columns(4),['Assessments','Candidates','Review','Rejected'],[r['assessed'],*[r['counts'].get(k,0) for k in ORDER]]):col.metric(label,value)
    d=st.selectbox('Profitability decision',['All',*ORDER],key='phase34g_decision'); m=st.selectbox('Profitability market',['All','IE','UK'],key='phase34g_market'); e=st.selectbox('Profitability engine',['All','RESELLING','FBA_LAUNCH'],key='phase34g_engine'); s=st.selectbox('Financial scenario',['All',*(x[0] for x in SCENARIOS)],key='phase34g_scenario'); f=st.selectbox('Fulfilment method',['All','FBA','FBM'],key='phase34g_method')
    rows=filtered(r,d,m,e,s,f); fields=('scenario','supplier_ref','offer_ref','market','engine','method','decision','score','component_coverage_points','currency','contribution_per_order','scenario_earnings','peak_cash_eur','funding_gap_eur')
    st.dataframe(pd.DataFrame([{k:x[k] for k in fields} for x in rows],columns=fields),hide_index=True)
    if not rows:st.info('No matching assessments.');return
    names=[f"{x['scenario']} / {x['supplier_ref']} / {x['offer_ref']} / {x['method']}" for x in rows]; x=rows[names.index(st.selectbox('Profitability assessment details',names,key='phase34g_details'))]
    st.write('Decision:',x['decision'],'Reasons:',x['reasons']); st.write('Prior decisions:',x['metrics_decision'],x['stress_decision'],x['capital_decision'])
    st.dataframe([dict(component=k,points=v,maximum=WEIGHTS[k]) for k,v in x['components'].items()],hide_index=True)
    values=[{'scenario':k,'earnings':float(x[v])} for k,v in [('Baseline','scenario_earnings'),('Moderate','moderate_earnings'),('Severe','severe_earnings')] if x[v] is not None]
    if values:st.caption('Conditional earnings in '+x['currency']);st.bar_chart(pd.DataFrame(values).set_index('scenario'))
    st.write('Peak cash EUR:',x['peak_cash_eur'],'Funding gap EUR:',x['funding_gap_eur'],'Sell-through %:',x['sell_through_percent'],'Recovery day:',x['recovery_day'])
    st.caption('Scores are provisional, not probabilities. Missing components receive no points; no reweighting. Ranking is diagnostic across fixtures, not a portfolio recommendation. Cached synthetic fixtures are independently computed, not loaded from scheduled artifacts.')

if __name__=='__main__':print(json.dumps(research(),indent=2,allow_nan=False))
