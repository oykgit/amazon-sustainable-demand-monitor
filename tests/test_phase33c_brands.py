import pytest
from phase33c_brands import assess, demo, base, brand_fixture
from phase33b_sellers import context, evidence

@pytest.mark.parametrize('name,status',[('distributed','SYNTHETIC_SCREENING_CANDIDATE'),('overlap','SYNTHETIC_SCREENING_CANDIDATE'),('major_dominated','SYNTHETIC_REJECT'),('low_private_fba','SYNTHETIC_REJECT'),('missing_ownership','REVIEW_REQUIRED'),('grouped_ownership','REVIEW_REQUIRED'),('upstream_rejection','SYNTHETIC_REJECT'),('irish_reselling','SYNTHETIC_SCREENING_CANDIDATE'),('irish_fba','REVIEW_REQUIRED')])
def test_cases(name,status): assert demo()['cases'][name]['status']==status

def test_overlap():
    r=demo()['cases']['overlap']; assert (r['major_brand_count'],r['amazon_retail_count'],r['major_or_amazon_count'],r['major_amazon_overlap'])==(5,3,5,3)

def test_group():
    r=demo()['cases']['grouped_ownership']; assert r['owner_hhi']==10000 and r['brand_hhi']==666.67

def test_missing(): assert demo()['cases']['missing_ownership']['owner_hhi'] is None

def test_mixed(): assert demo()['cases']['low_private_fba']['private_label_fba_count']==7

@pytest.mark.parametrize('k,v',[('market','IE'),('query','other'),('observed_at','2025-01-01T00:00:00Z'),('scope','LIVE'),('major',1),('owner','unknown')])
def test_invalid(k,v):
    r=base(); c=context(); e=brand_fixture(r,c); e['brand 1'][k]=v
    with pytest.raises(ValueError): assess(r,brand_evidence=e,seller_units=evidence(r,c),**c)

def test_conflicting_owner():
    r=base(); c=context(); e=brand_fixture(r,c,major=(1,),group=True)
    with pytest.raises(ValueError,match='CONFLICTING_OWNER'): assess(r,brand_evidence=e,**c)

def test_unknown_brand():
    r=base(); c=context(); e=brand_fixture(r,c); e['extra']=e['brand 1']
    with pytest.raises(ValueError): assess(r,brand_evidence=e,**c)

def test_boundary():
    r=[dict(x,fulfilment='FBM') if i<7 else x for i,x in enumerate(base())]; c=context()
    a=assess(r,brand_evidence=brand_fixture(r,c,major=(1,2,3,4,5)),seller_units=evidence(r,c),**c)
    assert a['private_label_fba_count']==8 and a['status']=='SYNTHETIC_SCREENING_CANDIDATE'

def test_safety():
    for r in demo()['cases'].values():
        assert all(r[k] is False for k in ('brand_ownership_verified','market_share_verified','competition_verified','provider_origin_authenticated','live_authorized','purchases_enabled','production_ready'))
        assert all(r[k]==0 for k in ('network_requests','paid_calls','database_writes','verified_opportunities'))

def test_upstream_review():
    r=base(); c=context(); a=assess(r,brand_evidence=brand_fixture(r,c),**c)
    assert a['status']=='REVIEW_REQUIRED'
