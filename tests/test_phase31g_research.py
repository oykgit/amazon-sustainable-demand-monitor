import json
import pytest
from phase31g_research import research, filtered, render_preview

def test_report():
    r=research(); assert r['pairs']==4; assert len(r['history'])==4; assert len(r['provider_routes'])==4
    assert all(x['observed_months']==12 for x in r['history'])
    assert json.loads(json.dumps(r))==r
    assert r['counts']=={'SCREENING_CANDIDATE':1,'REJECT_CONFLICT':1,'REVIEW_REQUIRED':1,'NON_POSITIVE_SPREAD':1}

@pytest.mark.parametrize('decision,count',[('All',4),('Candidate',1),('Review required',1),('Rejected',2)])
def test_filter(decision,count):
    assert len(filtered(research(),decision))==count

def test_safety():
    r=research(); assert all(r[k]==0 for k in ('network_requests','paid_calls','database_writes','verified_opportunities'))
    assert all(r[k] is False for k in ('live_authorized','purchases_enabled','profitability_verified','demand_verified'))
    assert filtered(r,'Candidate')[0]['pre_fee_same_currency_spread']=='6.00'
    assert all(not x['identity_verified'] for x in r['rows'])

def test_repeatable(): assert research()==research()

def test_streamlit():
    pytest.importorskip('streamlit')
    from streamlit.testing.v1 import AppTest
    a=AppTest.from_string('import streamlit as st\nfrom phase31g_research import render_preview\nrender_preview(st)').run()
    assert not a.exception
    assert len(a.dataframe[0].value)==4
    a.selectbox[0].select('Rejected').run()
    assert not a.exception
    assert len(a.dataframe[0].value)==2
