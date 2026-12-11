import pytest
from phase43d_development import assess, fixture, report, feedback, check_plan, COMMON, SPECIFIC, FOOD, CROSS
from phase43a_foundation import STRATEGIES

def run(f):
    a,q,c,r,k=f
    return assess(*a,q,c,r,**k)

@pytest.mark.parametrize('market',['UK','IE'])
@pytest.mark.parametrize('strategy',STRATEGIES)
def test_positive(market,strategy):
    x=run(fixture(market,strategy)); assert x['status']=='OFFLINE_SCREEN_READY'
    assert not x['legal_certification'] and not x['commercial_recommendation_allowed'] and x['purchase_quantity']==0
    assert set(FOOD)<=set(x['required_checks']); assert x['development_plan']

@pytest.mark.parametrize('strategy',STRATEGIES)
@pytest.mark.parametrize('field',COMMON)
@pytest.mark.parametrize('status',['UNKNOWN','FAIL'])
def test_material_checks(strategy,field,status):
    f=fixture(strategy=strategy); next(c for c in f[2] if c['check']==field)['status']=status
    x=run(f); assert x['status']==('REJECT' if status=='FAIL' else 'DEFER'); assert field in x['missing']

@pytest.mark.parametrize('field,value',[('market','IE'),('strategy','GENERIC'),('method','FBM'),('product_id','FIX-WRONG'),('reference_id','FIX-WRONG'),('revision','FIX-OLD'),('supplier_id','FIX-OTHER'),('quote_id','FIX-OTHER'),('supplier_country','IE'),('inventory_country','IE'),('kind','VERIFIED'),('source',''),('observed_on','2025-01-01'),('observed_on','2027-01-01'),('valid_until','2025-01-01'),('status','OK'),('check','NOT_A_CHECK')])
def test_bad_check(field,value):
    f=fixture(); f[2][0][field]=value; x=run(f); assert x['status']=='DEFER' and x['invalid_checks']==1

@pytest.mark.parametrize('market',['UK','IE'])
@pytest.mark.parametrize('strategy',STRATEGIES)
def test_missing_check(market,strategy):
    f=fixture(market,strategy); missing=f[2].pop()['check']; x=run(f); assert x['status']=='DEFER' and missing in x['missing']

@pytest.mark.parametrize('theme',['DURABILITY','PACKAGING','INSTRUCTIONS','SIZE','ACCESSORIES','ASSEMBLY'])
def test_improvement(theme):
    f=fixture();
    for r in f[3]: r['theme']=theme
    x=run(f); h=x['feedback']['hypotheses'][0]; assert h['theme']==theme and h['observations']==3 and len(h['evidence'])==3
    assert not x['feedback']['prevalence_verified']

def test_duplicate_reviews_do_not_create_hypothesis():
    a,q,c,r,k=fixture(); x=assess(*a,q,c,[r[0]]*3,**k); assert x['status']=='DEFER' and x['feedback']['duplicates']==2

def test_conflicting_reviews():
    f=fixture(); f[3].append(dict(f[3][0],theme='SAFETY')); x=run(f); assert x['status']=='DEFER' and x['feedback']['safety_alert'] and x['feedback']['conflicts']==1

@pytest.mark.parametrize('field,value',[('market','IE'),('reference_id','FIX-OTHER'),('review_id','REAL'),('kind','VERIFIED'),('theme','UNKNOWN'),('source',''),('observed_on','2027-01-01')])
def test_invalid_review(field,value):
    f=fixture(); f[3][0][field]=value; x=run(f); assert x['status']=='DEFER' and x['feedback']['invalid']==1

def test_safety_alert_all_strategies():
    for s in STRATEGIES:
        f=fixture(strategy=s); f[3][0]['theme']='SAFETY'; x=run(f); assert x['status']=='DEFER' and 'SAFETY_COMPLAINT_INVESTIGATION' in x['missing']

def test_conflicting_checks():
    f=fixture(); f[2].append(dict(f[2][0],source='fixture:other')); assert run(f)['conflicting_checks']==1; assert run(f)['status']=='DEFER'

def test_duplicate_checks():
    f=fixture(); f[2].append(dict(f[2][0])); assert run(f)['status']=='OFFLINE_SCREEN_READY'

@pytest.mark.parametrize('strategy',STRATEGIES)
def test_supplier_and_exclusion(strategy):
    f=fixture(strategy=strategy); f[1][0]['unit_price']=None; assert run(f)['status']=='DEFER'
    f=fixture(strategy=strategy); f[0][-1][f[0][4]][0].update(category='PET_FOOD',intended_ingestion=True); assert run(f)['status']=='REJECT'

def test_plan_food_cross_border_and_strategy():
    for s in STRATEGIES:
        domestic=check_plan('UK',s,'HOME_STORAGE','GB','GB'); cross=check_plan('UK',s,'KITCHEN_UTENSIL','CN','GB'); assert set(FOOD+CROSS)<=set(cross); assert not set(FOOD+CROSS)&set(domestic); assert set(SPECIFIC[s])<=set(domestic)

def test_report():
    r=report(); assert r['counts']=={'OFFLINE_SCREEN_READY':6,'DEFER':7,'REJECT':2}; assert not r['production_ready'] and r['network_requests']==0

def test_changed_quote_invalidates_compliance_claims():
    f=fixture(); f[1][0]['unit_price']='4'; x=run(f); assert x['status']=='DEFER' and x['invalid_checks']==len(f[2])
