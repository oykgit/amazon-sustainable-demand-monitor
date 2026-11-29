import json
from pathlib import Path
import pytest
import phase33g_dashboard as g
from phase33e_suppliers import fixtures
from phase33f_logistics import logistics_fixture

@pytest.fixture(scope='module')
def report(): return g.research()

def find(report,scenario,supplier): return next(x for x in report['rows'] if x['scenario']==scenario and x['supplier_ref']==supplier)

def test_counts(report):
    assert report['assessed']==24 and report['counts']=={'Candidate':7,'Review':8,'Rejected':9}
    assert json.loads(json.dumps(report,allow_nan=False))==report

@pytest.mark.parametrize('decision,n',[('All',24),('Candidate',7),('Review',8),('Rejected',9)])
def test_decision_filter(report,decision,n): assert len(g.filtered(report,decision))==n

@pytest.mark.parametrize('market,engine,n',[('UK','FBA_LAUNCH',6),('IE','RESELLING',18),('IE','FBA_LAUNCH',0),('UK','RESELLING',0)])
def test_scope_filter(report,market,engine,n): assert len(g.filtered(report,market=market,engine=engine))==n

def test_scenario_filter(report): assert len(g.filtered(report,scenario='irish'))==6

def test_invalid_filter(report):
    with pytest.raises(ValueError): g.filtered(report,scenario='unknown')

def test_scores(report):
    assert sum(g.WEIGHTS.values())==100
    for x in report['rows']:
        assert x['score']==sum(v or 0 for v in x['components'].values())
        assert x['component_coverage_points']==sum(g.WEIGHTS[k] for k,v in x['components'].items() if v is not None)
        assert all(v is None or 0<=v<=g.WEIGHTS[k] for k,v in x['components'].items())
        assert x['score']<=x['component_coverage_points']<=100

def test_decision_first(report):
    assert [g.ORDER[x['decision']] for x in report['rows']]==sorted(g.ORDER[x['decision']] for x in report['rows'])
    for x in g.filtered(report,'Candidate'): assert x['score']>=70 and x['component_coverage_points']==100 and not x['reasons']

def test_budget_reject(report):
    x=find(report,'irish','FIX-SUP4'); assert x['decision']=='Rejected' and x['score']==85 and 'BUDGET_EXCEEDED' in x['reasons']

def test_matching_reject(report):
    x=find(report,'irish','FIX-SUP5'); assert x['decision']=='Rejected' and 'PACK_COUNT_CONFLICT' in x['reasons'] and x['components']['matching']==0

def test_supplier_failure(report):
    x=find(report,'supplier_failure','FIX-SUP1'); assert x['decision']=='Rejected' and x['score']==85 and x['components']['reliability']==0

def test_missing_cost(report):
    x=find(report,'missing_cost','FIX-SUP1'); assert x['decision']=='Review' and x['components']['cost_capital'] is None and x['component_coverage_points']==85

def test_fba_never_promoted(report):
    for x in g.filtered(report,engine='FBA_LAUNCH'): assert x['decision']!='Candidate' and (x['components']['matching'] is None or x['components']['matching']==0)

def test_cash_cost_distinct(report):
    x=find(report,'irish','FIX-SUP3'); assert x['cash_required_eur']=='360.00' and x['net_landed_per_pack']=='3.45' and x['score']==95

def test_safety(report):
    for x in [report,*report['rows']]:
        assert all(type(x[k]) is int and x[k]==0 for k in g.ZERO)
        assert all(x[k] is False for k in g.FALSE)

def test_unsafe_stage(monkeypatch):
    orig=g.structure
    monkeypatch.setattr(g,'structure',lambda *a,**k:dict(orig(*a,**k),live_authorized=True))
    r,c=fixtures()
    with pytest.raises(RuntimeError,match='Unsafe'): g.assess(r,logistics=logistics_fixture(c),**c)

def test_mismatched_offer(monkeypatch):
    orig=g.logistics_assess
    def corrupt(*a,**k):
        r=orig(*a,**k); r['offers'].pop(); return r
    monkeypatch.setattr(g,'logistics_assess',corrupt)
    r,c=fixtures()
    with pytest.raises(RuntimeError,match='Offer scope'): g.assess(r,logistics=logistics_fixture(c),**c)

def test_stale_logistics():
    r,c=fixtures(); q=logistics_fixture(c); q[0]['observed_at']='2026-11-25T06:00:00Z'; out=g.assess(r,logistics=q,**c)
    x=next(x for x in out['rows'] if x['supplier_ref']=='FIX-SUP1'); assert x['decision']=='Review' and x['components']['reliability'] is None and x['components']['logistics'] is None

def test_repeatability(report): assert g.research()==report

def test_app_hook():
    s=Path('app.py').read_text(); assert s.count('render_competition_assessment(st)')==1 and 'render_historical_assessment(st)' in s and 'navigation_band(TERTIARY_NAV' in s

def test_streamlit():
    pytest.importorskip('streamlit')
    from streamlit.testing.v1 import AppTest
    a=AppTest.from_string('import streamlit as st\nfrom phase33g_dashboard import render_preview\nrender_preview(st)').run(timeout=30)
    assert not a.exception and len(a.dataframe[0].value)==24
    a.selectbox[0].select('Candidate').run(timeout=30)
    assert not a.exception and len(a.dataframe[0].value)==7
    a.selectbox[1].select('UK').run(timeout=30)
    assert not a.exception and len(a.dataframe[0].value)==0
    a.selectbox[0].select('All').run(timeout=30)
    assert not a.exception and len(a.dataframe[0].value)==6
