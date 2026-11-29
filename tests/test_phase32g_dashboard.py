import json
import pytest
import phase32g_dashboard as g

@pytest.fixture(scope='module')
def report(): return g.research()

def test_counts(report):
    assert report['assessed']==8
    assert report['counts']=={'Candidate':1,'Provisional':1,'Review':2,'Rejected':3,'Blocked':1}
    assert json.loads(json.dumps(report,allow_nan=False))==report

@pytest.mark.parametrize('decision,n',[('All',8),('Candidate',1),('Provisional',1),('Review',2),('Rejected',3),('Blocked',1)])
def test_filter(report,decision,n): assert len(g.filtered(report,decision))==n

def test_market_engine(report):
    rows=g.filtered(report,market='IE',engine='FBA_LAUNCH'); assert {x['scenario'] for x in rows}=={'stable24','stockout'}
    assert not g.filtered(report,'Candidate','UK')
    with pytest.raises(ValueError): g.filtered(report,'bogus')

def test_priority(report):
    assert [x['scenario'] for x in report['rows']][:3]==['stable24','stable','stockout']
    assert g.filtered(report,'Rejected')[0]['historical_score']==70

def test_charts(report):
    for r in report['rows']:
        for k in ('rank_history','price_history','availability_history'):
            assert len(r[k])==(0 if r['decision']=='Blocked' else r['months'])
    assert g.filtered(report,'Review')[0]['availability_history'][4]['observed_in_stock_pct']==0
    assert next(x for x in report['rows'] if x['scenario']=='seasonal')['recurring_peak_months']==['11','12']

def test_safety(report):
    for r in [report,*report['rows']]:
        assert all(r[k]==0 for k in g.ZERO)
        assert all(r[k] is False for k in g.FALSE)

def test_unsafe_upstream(monkeypatch):
    d=g.demo(); d['cases']['stable']['live_authorized']=True
    monkeypatch.setattr(g,'demo',lambda:d)
    with pytest.raises(RuntimeError,match='Unsafe'): g.research()

def test_repeatability(report): assert g.research()==report

def test_streamlit():
    pytest.importorskip('streamlit')
    from streamlit.testing.v1 import AppTest
    a=AppTest.from_string('import streamlit as st\nfrom phase32g_dashboard import render_preview\nrender_preview(st)').run(timeout=30)
    assert not a.exception and len(a.dataframe[0].value)==8
    a.selectbox[0].select('Rejected').run(timeout=30)
    assert not a.exception and len(a.dataframe[0].value)==3
    a.selectbox[0].select('Blocked').run(timeout=30)
    assert not a.exception and len(a.dataframe[0].value)==1
    a.selectbox[1].select('IE').run(timeout=30)
    assert not a.exception and len(a.dataframe[0].value)==0
