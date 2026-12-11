import pytest
from phase43g_performance import assess, fixture, report
from phase43a_foundation import STRATEGIES, METHODS

@pytest.mark.parametrize('m',['UK','IE'])
@pytest.mark.parametrize('s',STRATEGIES)
@pytest.mark.parametrize('method',METHODS)
def test_positive(m,s,method):
    *a,kw=fixture(m,s,method); r=assess(*a,**kw)
    assert r['status']=='OFFLINE_ASSESSED'
    assert r['metrics']['sold']==42 and r['metrics']['stock']==8
    assert r['metrics']['operating_profit_eur']=='567.00'
    assert r['advisory']['illustrative_quantity']==64
    assert r['purchase_quantity']==0 and not r['purchases_enabled'] and not r['commercial_recommendation_allowed']

@pytest.mark.parametrize('key,value',[('opening',True),('received',-1),('sold',100),('closing',2),('gross_sales','NaN'),('refunds','999'),('output_tax','999'),('fees','-1'),('advertising',False),('forecast_units',-1),('forecast_profit','inf'),('date','2020-01-01')])
def test_invalid_day(key,value):
    *a,kw=fixture(); a[2]['daily'][0][key]=value
    assert assess(*a,**kw)['status']=='DEFER'

@pytest.mark.parametrize('key,value',[('kind','VERIFIED'),('currency','GBP'),('scope_hash','bad'),('source',''),('daily',[])])
def test_invalid_evidence(key,value):
    *a,kw=fixture(); a[2][key]=value
    assert assess(*a,**kw)['status']=='DEFER'

@pytest.mark.parametrize('key,value',[('unit_cash_eur','0'),('fixed_cash_eur','-1'),('moq',0),('lead_days',0),('safety_days',91),('coverage_days',0),('supplier_id','other'),('scope_hash','bad'),('observed_on','2020-01-01'),('kind','VERIFIED'),('incoming',[{'id':'x','quantity':3,'eta':'2020-01-01'}]),('available_cash_eur','NaN')])
def test_invalid_supply(key,value):
    *a,kw=fixture(); a[2]['supply'][key]=value
    assert assess(*a,**kw)['status']=='DEFER'

@pytest.mark.parametrize('key,value,action',[('available_cash_eur','20','DEFER_CAPITAL_OR_MOQ'),('committed_cash_eur','400','DEFER_CAPITAL_OR_MOQ'),('moq',100,'DEFER_CAPITAL_OR_MOQ')])
def test_cash_gate(key,value,action):
    *a,kw=fixture(); a[2]['supply'][key]=value; r=assess(*a,**kw)
    assert r['advisory']['action']==action and r['advisory']['illustrative_quantity']==0

def test_loss():
    *a,kw=fixture(); a[2]['daily'][0]['other_costs']='999'; r=assess(*a,**kw)
    assert r['advisory']['action']=='REVIEW_SUSPEND_OR_EXIT' and r['advisory']['illustrative_quantity']==0

def test_missing_classification():
    *a,kw=fixture(); a[3].clear(); assert assess(*a,**kw)['status']=='DEFER'

def test_ingestible():
    *a,kw=fixture(); r=next(iter(a[3].values()))[0]; r.update(category='FOOD',intended_ingestion=True)
    assert assess(*a,**kw)['status']=='REJECT'

def test_chain():
    *a,kw=fixture(); a[2]['daily'][1].update(opening=48,closing=45); assert assess(*a,**kw)['reason']=='STOCK_CHAIN_MISMATCH'

def test_duplicate_incoming():
    *a,kw=fixture(); lot=dict(id='x',quantity=100,eta='2027-01-01'); a[2]['supply']['incoming']=[lot,lot]; assert assess(*a,**kw)['status']=='DEFER'

def test_report():
    r=report(); assert r['counts']=={'OFFLINE_ASSESSED':12}; assert not r['production_ready']
