from datetime import date
import pytest
from phase32a_quality import fixture
from phase32e_price import assess_price, demo

END=date(2026,11,28)
def run(rows, **kw):
    return assess_price(rows,**dict(dict(market='UK',asin='B000TEST01',as_of=END),**kw))

@pytest.fixture(scope='module')
def cases(): return demo()['cases']

@pytest.mark.parametrize('name,status',[('stable','SYNTHETIC_PRICE_AVAILABILITY_CANDIDATE'),('stable_24','SYNTHETIC_PRICE_AVAILABILITY_CANDIDATE'),('declining','REJECT_PRICE_DETERIORATION'),('volatile','REVIEW_REQUIRED'),('stockout','REVIEW_REQUIRED'),('offer_change','REVIEW_REQUIRED'),('weak_rank','REVIEW_REQUIRED'),('sparse','INSUFFICIENT_EVIDENCE')])
def test_decisions(cases,name,status): assert cases[name]['status']==status

@pytest.mark.parametrize('name,reason',[('declining','PRICE_DETERIORATION'),('volatile','PRICE_VOLATILITY'),('stockout','REPEATED_STOCKOUT_SAMPLES'),('stockout','WEAK_AVAILABILITY_MONTH'),('offer_change','OFFER_COUNT_VOLATILITY'),('weak_rank','UPSTREAM_NOT_CANDIDATE')])
def test_reasons(cases,name,reason): assert reason in cases[name]['reasons']

def test_price_reference(cases):
    assert cases['stable']['price']['conservative_reference']=='20.00'
    assert cases['declining']['price']['conservative_reference']=='20.00'

def test_availability(cases):
    a=cases['stockout']['availability']; assert a['longest_out_of_stock_sample_run']==20 and a['observed_in_stock_pct']==91.67

def test_currency(cases): assert cases['stable_24']['currency']=='EUR'

def test_duplicate():
    r=fixture(END); a=run(r); b=run(r+[dict(r[0])]); assert a['price']==b['price'] and b['duplicates_removed']==1

def test_conflict():
    r=fixture(END); assert run(r+[dict(r[0],value='21')])['status']=='INSUFFICIENT_EVIDENCE'

def test_amazon_series_separate():
    r=fixture(END); a=run(r+[dict(r[0],series='AMAZON',value='1')]); assert a['price']['observed_min']=='20.00'

def test_zero_offers():
    r=fixture(END)
    for x in r:
        if x['kind']=='OFFER_COUNT': x['value']=0
    assert 'ZERO_OFFER_MONTH' in run(r)['reasons']

def test_unknown_breaks_run():
    r=fixture(END); s=[x for x in r if x['kind']=='AVAILABILITY'];
    for x in s[:4]+s[5:9]: x['value']='OUT_OF_STOCK'
    s[4]['value']='UNKNOWN'
    assert run(r)['availability']['longest_out_of_stock_sample_run']==4

def test_non_synthetic_block(): assert not run(fixture(END),source='normalized_fixture')['screening_candidate']

def test_safety(cases):
    for a in cases.values():
        assert not any(a[k] for k in ('live_authorized','purchases_enabled','profitability_verified','price_forecast_verified','availability_continuous_verified','demand_verified','network_requests','paid_calls','database_writes','verified_opportunities'))
