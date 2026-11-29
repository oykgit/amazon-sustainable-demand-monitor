import pytest
from phase32f_scoring import demo, WEIGHTS, assess_risk
from phase32a_quality import fixture
from datetime import date

@pytest.fixture(scope='module')
def cases(): return demo()['cases']

@pytest.mark.parametrize('name,status', [('stable','PROVISIONAL_12_MONTH_CANDIDATE'),('stable24','SYNTHETIC_24_MONTH_CANDIDATE'),('weak','REJECT_UPSTREAM_OR_PRICE'),('declining_price','REJECT_UPSTREAM_OR_PRICE'),('seasonal','REJECT_UPSTREAM_OR_PRICE'),('stockout','REVIEW_REQUIRED'),('sparse','BLOCKED_INSUFFICIENT_EVIDENCE'),('uncalibrated','REVIEW_REQUIRED')])
def test_decisions(cases,name,status): assert cases[name]['status']==status

def test_weights(): assert sum(WEIGHTS.values())==100

def test_missing_seasonality(cases):
    assert cases['stable']['components']['seasonality'] is None
    assert cases['stable']['historical_score']==85

def test_full_score(cases): assert cases['stable24']['historical_score']==100

def test_missing_evidence(cases): assert cases['sparse']['historical_score'] is None

def test_upstream_rejection(cases):
    assert cases['weak']['stages']['price']=='REVIEW_REQUIRED'
    assert not cases['weak']['screening_candidate']
    assert cases['weak']['risk']=='HIGH'

def test_high_score_cannot_override(cases):
    assert cases['declining_price']['historical_score']>=70
    assert not cases['declining_price']['screening_candidate']

def test_stockout_penalty(cases): assert cases['stockout']['components']['availability']==0

def test_unknown_benchmark(cases): assert cases['uncalibrated']['components']['sustained'] is None

@pytest.mark.parametrize('name',['stable','stable24','weak','declining_price','seasonal','stockout','sparse','uncalibrated'])
def test_safety(cases,name):
    r=cases[name]
    assert all(r[k] is False for k in ('live_authorized','purchases_enabled','demand_verified','profitability_verified','category_calibrated','provider_origin_authenticated','sales_volume_verified'))
    assert all(r[k]==0 for k in ('network_requests','paid_calls','database_writes','verified_opportunities'))
    assert r['historical_score'] is None or 0<=r['historical_score']<=100

def test_conflicting_input():
    end=date(2026,11,28); rows=fixture(end); rows.append(dict(rows[0],value='99'))
    assert assess_risk(rows,market='UK',asin='B000TEST01',as_of=end)['status']=='BLOCKED_INSUFFICIENT_EVIDENCE'
