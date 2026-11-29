import pytest
from phase33e_suppliers import assess, fixtures, demo

def test_demo():
    d=demo()['cases']; assert d['irish_reselling']['decision_counts']=={'SYNTHETIC_SOURCING_CANDIDATE':4,'REVIEW_REQUIRED':1,'SYNTHETIC_REJECT':1}; assert d['duplicate']['duplicate_offers']==1

def test_cost():
    r,c=fixtures(); out=assess(r,**c)['offers']; assert out[0]['minimum_stock_cost']=='65.00'; assert out[3]['minimum_stock_cost']=='1000.00'

@pytest.mark.parametrize('field,value,reason',[('pack_count',1,'PACK_COUNT_CONFLICT'),('brand','Other','BRAND_CONFLICT'),('model','X2','MODEL_CONFLICT'),('variant','Red','VARIANT_CONFLICT'),('gtin','4006381333932','INVALID_GTIN')])
def test_identity(field,value,reason):
    r,c=fixtures(); o=c['offers'][0]; o['identity'][field]=value; c['offers']=[o]
    if field=='gtin':
        with pytest.raises(ValueError): assess(r,**c)
    else: assert reason in assess(r,**c)['offers'][0]['hard_flags']

@pytest.mark.parametrize('field,value,reason',[('moq',None,'MOQ_UNKNOWN'),('price',None,'PRICE_UNKNOWN'),('condition','UNKNOWN','CONDITION_UNKNOWN'),('availability','OUT_OF_STOCK','AVAILABILITY_OUT_OF_STOCK'),('observed_at','2026-11-25T00:00:00Z','STALE_OFFER')])
def test_review(field,value,reason):
    r,c=fixtures(); o=c['offers'][0]; o[field]=value; c['offers']=[o]; x=assess(r,**c)['offers'][0]; assert x['status']=='REVIEW_REQUIRED' and reason in x['reasons']

@pytest.mark.parametrize('field,value',[('market','UK'),('currency','GBP'),('scope','LIVE'),('moq',True),('moq',0),('price','-1'),('observed_at','2027-01-01T00:00:00Z')])
def test_invalid(field,value):
    r,c=fixtures(); c['offers'][0][field]=value
    with pytest.raises(ValueError): assess(r,**c)

def test_fba():
    r,c=fixtures('UK','FBA_LAUNCH'); assert not any(x['status']=='SYNTHETIC_SOURCING_CANDIDATE' for x in assess(r,**c)['offers'])

def test_conflict():
    r,c=fixtures(); c['offers'].append(dict(c['offers'][0],price='9.00')); d=assess(r,**c); assert d['conflicting_offers']==1; assert any('CONFLICTING_OFFER' in x['reasons'] and x['status']=='REVIEW_REQUIRED' for x in d['offers'])

def test_missing_gtin():
    r,c=fixtures(); c['offers'][0]['identity']['gtin']=None; assert any('GTIN_UNKNOWN' in x['reasons'] for x in assess(r,**c)['offers'])

def test_safety():
    r,c=fixtures(); d=assess(r,**c); assert all(d[k] is False for k in ('live_authorized','purchases_enabled','production_ready','identity_verified','supplier_verified','profitability_verified')); assert d['network_requests']==d['paid_calls']==d['database_writes']==0

def test_upstream_rejection():
    from phase33b_sellers import evidence
    r,c=fixtures('UK','FBA_LAUNCH'); c['seller_units']=evidence(r,c,99); d=assess(r,**c); assert all(x['status']=='SYNTHETIC_REJECT' for x in d['offers'])
