import json
from pathlib import Path
from copy import deepcopy
from collections import Counter
import pytest
import phase34g_dashboard as g

@pytest.fixture(scope='module')
def report():return g.research()

@pytest.fixture(scope='module')
def upstream():
    rows,c=g.inputs('IE','RESELLING','AMAZON'); p=g.policy_fixture(c)
    return g.metrics(rows,policy=p,**c),g.stress(rows,policy=p,**c),g.capital(rows,policy=p,capital_policy=g.policy_for(c),**c)

def test_counts(report):
    assert report['assessed']==78 and report['counts']=={'Review':13,'Rejected':65}
    assert json.loads(json.dumps(report,allow_nan=False))==report

@pytest.mark.parametrize('decision,n',[('All',78),('Candidate',0),('Review',13),('Rejected',65)])
def test_decision(report,decision,n):assert len(g.filtered(report,decision=decision))==n

@pytest.mark.parametrize('key,value,n',[('market','UK',12),('market','IE',66),('engine','FBA_LAUNCH',12),('engine','RESELLING',66),('method','FBA',36),('method','FBM',42),('scenario','irish_ebay',6),('scenario','missing_payout',12)])
def test_filters(report,key,value,n):assert len(g.filtered(report,**{key:value}))==n

def test_intersection(report):assert not g.filtered(report,market='UK',engine='RESELLING')

def test_invalid_filter(report):
    with pytest.raises(ValueError):g.filtered(report,method='unknown')

def test_score(report):
    assert sum(g.WEIGHTS.values())==100
    for x in report['rows']:
        assert x['score']==(sum(v or 0 for v in x['components'].values()) if x['component_coverage_points'] else None)
        assert x['component_coverage_points']==sum(g.WEIGHTS[k] for k,v in x['components'].items() if v is not None)
        assert all(v is None or 0<=v<=g.WEIGHTS[k] for k,v in x['components'].items())
        assert (x['score'] or 0)<=x['component_coverage_points']<=100

def test_no_promotion(report):
    for x in report['rows']:
        if 'Rejected' in (x['metrics_decision'],x['stress_decision'],x['capital_decision']):assert x['decision']=='Rejected'
        if x['funding_gap_eur'] is not None and g.number(x['funding_gap_eur'])>0:assert x['decision']=='Rejected' and x['components']['capital']==0

def test_missing(report):
    for x in g.filtered(report,scenario='missing_payout'):assert x['components']['capital'] is None and x['components']['turnover'] is None and x['component_coverage_points']<=70

@pytest.mark.parametrize('v,expected',[(None,None),('-1',0),('0',0),('4',10),('8',20),('12',20)])
def test_points(v,expected):assert g.points(v,8,20)==expected

@pytest.mark.parametrize('v',[True,'NaN','Infinity'])
def test_invalid_points(v):
    with pytest.raises(ValueError):g.points(v,8,20)

def test_safety(report):
    g.safe(report)
    for x in report['rows']:g.safe(x)

@pytest.mark.parametrize('kind',['unsafe','duplicate','scope','missing','stress_mismatch','invalid_gap'])
def test_tamper(upstream,kind):
    m,s,c=deepcopy(upstream)
    if kind=='unsafe':c['rows'][0]['purchases_enabled']=True
    if kind=='duplicate':c['rows'].append(c['rows'][0])
    if kind=='scope':m['market']='UK'
    if kind=='missing':s['scenarios']['moderate']['rows'].pop()
    if kind=='stress_mismatch':c['rows'][0]['stress_decision']='Synthetic stress candidate'
    if kind=='invalid_gap':next(x for x in c['rows'] if x['simulation'])['simulation']['peak_funding_gap_eur']='99999'
    with pytest.raises(ValueError):g.combine(m,s,c)

def test_app_hook():
    s=Path('app.py').read_text();assert s.count('render_profitability_assessment(st)')==1 and 'render_competition_assessment(st)' in s and 'navigation_band(TERTIARY_NAV' in s

def test_streamlit():
    pytest.importorskip('streamlit')
    from streamlit.testing.v1 import AppTest
    a=AppTest.from_string('import streamlit as st\nfrom phase34g_dashboard import render_preview\nrender_preview(st)').run(timeout=60)
    assert not a.exception and len(a.dataframe[0].value)==78
    a.selectbox[0].select('Candidate').run(timeout=60)
    assert not a.exception and len(a.dataframe[0].value)==0
    a.selectbox[0].select('All').run(timeout=60)
    a.selectbox[1].select('UK').run(timeout=60)
    assert not a.exception and len(a.dataframe[0].value)==12

def test_high_score_cannot_override_rejection(report):
    x=next(x for x in report['rows'] if x['scenario']=='irish_amazon' and x['supplier_ref']=='FIX-SUP3' and x['method']=='FBA')
    assert x['score']==73 and x['decision']=='Rejected' and x['funding_gap_eur']=='299.95'

def test_positive_decision_boundary(upstream):
    # Isolated scoring-contract fixture: not an actual upstream commercial opportunity.
    m,s,c=deepcopy(upstream)
    key=next(tuple(x[k] for k in g.KEYS) for x in m['rows'] if x['supplier_ref']=='FIX-SUP3' and x['method']=='FBA')
    def one(rows):return next(x for x in rows if tuple(x[k] for k in g.KEYS)==key)
    b=one(m['rows']); b.update(decision='Synthetic metrics candidate',contribution_per_order='8',margin_percent='35',earnings_to_initial_cash_percent='100',reasons=[])
    q=one(s['summary']);q.update(decision='Synthetic stress candidate',failed_scenarios=[],review_scenarios=[])
    for case in s['scenarios'].values():one(case['rows']).update(decision='Synthetic stress candidate',reasons=[])
    a=one(c['rows']);a.update(decision='Synthetic capital candidate',stress_decision='Synthetic stress candidate',stress_failed_scenarios=[],reasons=[])
    a['simulation'].update(peak_cash_committed_eur='100',peak_funding_gap_eur='0',completed_cycle=True,sell_through_percent='100',sustained_cash_recovery_day=20)
    x=one(g.combine(m,s,c));assert x['decision']=='Candidate' and x['score']>=70
    a['decision']='Review';assert one(g.combine(m,s,c))['decision']=='Review'
