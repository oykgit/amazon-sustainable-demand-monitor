import pytest
from phase33d_reviews import assess, demo, annotations, visual_fixture
from phase33c_brands import base, brand_fixture
from phase33b_sellers import context, evidence

@pytest.fixture
def setup():
    r=base(); c=context(); return r,c,dict(brand_evidence=brand_fixture(r,c),seller_units=evidence(r,c,120),complaints=annotations(r,c),visual=visual_fixture(r,c),**c)

@pytest.mark.parametrize('name,status,landscape',[
('open_landscape','SYNTHETIC_SCREENING_CANDIDATE','PASS'),('soft_cap','REVIEW_REQUIRED','SOFT_PASS'),('high_reviews','SYNTHETIC_REJECT','FAIL'),('high_ratings','SYNTHETIC_REJECT','FAIL'),('missing_visual','REVIEW_REQUIRED','PASS'),('missing_complaints','REVIEW_REQUIRED','PASS'),('upstream_reject','SYNTHETIC_REJECT','PASS'),('irish_reselling','SYNTHETIC_SCREENING_CANDIDATE','PASS'),('low_rating_reselling','REVIEW_REQUIRED','PASS')])
def test_demo(name,status,landscape):
    x=demo()['cases'][name]; assert (x['status'],x['review_landscape'])==(status,landscape)
    assert not x['purchases_enabled'] and not x['visual_analysis_performed'] and x['network_requests']==0

@pytest.mark.parametrize('count,expected',[(99,'PASS'),(100,'SOFT_PASS'),(300,'SOFT_PASS'),(301,'FAIL')])
def test_caps(setup,count,expected):
    r,c,k=setup; assert assess([dict(x,review_count=count) for x in r],**k)['review_landscape']==expected

def test_duplicate(setup):
    r,c,k=setup; k['complaints']+=k['complaints'][:1]; x=assess(r,**k); assert x['duplicate_annotations']==1 and x['complaint_sample_count']==3

def test_conflict(setup):
    r,c,k=setup; k['complaints'].append(dict(k['complaints'][0],theme='SIZE')); x=assess(r,**k); assert x['conflicting_annotations']==1 and x['status']=='REVIEW_REQUIRED' and not x['improvement_hypotheses']

def test_recurrence(setup):
    r,c,k=setup; assert assess(r,**k)['improvement_hypotheses'][0]['distinct_asins']==2

def test_single_product(setup):
    r,c,k=setup; k['complaints']=[dict(x,asin=r[0]['asin']) for x in k['complaints']]; assert not assess(r,**k)['improvement_hypotheses']

def test_partial_visual(setup):
    r,c,k=setup; k['visual']['compared_asins'].pop(); assert assess(r,**k)['visual_status']=='UNKNOWN'

def test_safety(setup):
    r,c,k=setup; k['complaints'][0]['theme']='SAFETY'; assert 'SAFETY_COMPLAINT_REVIEW' in assess(r,**k)['reasons']

@pytest.mark.parametrize('field,value',[('market','IE'),('stars',True),('asin','B999999999'),('theme','OTHER'),('scope','LIVE'),('review_ref','personal name')])
def test_invalid_annotation(setup,field,value):
    r,c,k=setup; k['complaints'][0][field]=value
    with pytest.raises(ValueError): assess(r,**k)
