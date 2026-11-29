import pytest
from phase33b_sellers import assess, context, evidence, demo, fixture

@pytest.mark.parametrize('name,status',[('distributed_uk','SYNTHETIC_SCREENING_CANDIDATE'),('concentrated','REVIEW_REQUIRED'),('listing_estimates_only','REVIEW_REQUIRED'),('weak_seller_units','SYNTHETIC_REJECT'),('low_price','SYNTHETIC_REJECT'),('irish_uncalibrated','REVIEW_REQUIRED'),('irish_reselling','SYNTHETIC_SCREENING_CANDIDATE'),('missing_seller','REVIEW_REQUIRED')])
def test_decisions(name,status):
    assert demo()['cases'][name]['status']==status

@pytest.mark.parametrize('name,key,value',[('distributed_uk','listing_hhi',666.67),('distributed_uk','qualifying_seller_count',15),('concentrated','top_seller_listing_pct',66.67),('concentrated','listing_hhi',4666.67),('listing_estimates_only','qualifying_seller_count',None),('missing_seller','listing_hhi',None),('irish_uncalibrated','price_floor',None),('irish_reselling','price_floor',None),('low_price','price_qualifying_count',0)])
def test_metrics(name,key,value): assert demo()['cases'][name][key]==value

@pytest.mark.parametrize('bad',[True,-1,1.5,'100'])
def test_invalid_units(bad):
    rows=[fixture(i) for i in range(1,16)]; c=context(); ev=evidence(rows,c,bad)
    with pytest.raises(ValueError): assess(rows,seller_units=ev,**c)

def test_wrong_scope():
    rows=[fixture(i) for i in range(1,16)]; c=context(); ev=evidence(rows,c); ev['FIX-S1']['market']='IE'
    with pytest.raises(ValueError): assess(rows,seller_units=ev,**c)

def test_safety():
    for r in demo()['cases'].values():
        for k in ('seller_sales_verified','market_share_verified','saturation_verified','live_authorized','purchases_enabled','production_ready'): assert r[k] is False
        for k in ('network_requests','paid_calls','database_writes','verified_opportunities'): assert r[k]==0

def test_variants():
    rows=[fixture(i,parent_asin='P000000001') for i in range(1,16)]; c=context(); r=assess(rows,seller_units=evidence(rows,c),**c)
    assert r['explicit_family_count']==1 and r['status']=='REVIEW_REQUIRED'
