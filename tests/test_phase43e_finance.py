import pytest
from decimal import Decimal as D
from phase43e_finance import assess, fixture, report, COST_FIELDS, integrated_compare
from phase43b_strategy import fixture as strategy_fixture, AS_OF
from phase43a_foundation import STRATEGIES, METHODS

def run(m='UK',s='GENERIC',method='FBA',change=None,**extra):
    a,q,ch,r,c,k=fixture(m,s,method)
    if change: change(a,q,ch,r,c,k)
    return assess(a,q,ch,r,c,**dict(k,**extra))

@pytest.mark.parametrize('market',['UK','IE'])
@pytest.mark.parametrize('strategy',STRATEGIES)
@pytest.mark.parametrize('method',METHODS)
def test_paths(market,strategy,method):
    x=run(market,strategy,method)
    assert x['status']=='OFFLINE_FINANCIAL_CANDIDATE'
    assert x['sourcing_cash']=='240.00'
    assert D(x['finance']['downside_profit'])<D(x['finance']['base_profit'])
    assert D(x['finance']['peak_cash'])<=600
    assert x['purchase_quantity']==0 and not x['commercial_recommendation_allowed']
    assert x['base']['sold_orders']==50 and x['downside']['sold_orders']==40

@pytest.mark.parametrize('field',COST_FIELDS)
@pytest.mark.parametrize('value',[None,'-1','NaN',True])
def test_invalid_cost(field,value):
    x=run(change=lambda a,q,ch,r,c,k:c.update({field:value}))
    assert x['status']=='DEFER' and x['finance'] is None

@pytest.mark.parametrize('field,value',[('currency','GBP'),('kind','VERIFIED'),('revision','bad'),('quote_fingerprint','bad'),('market','IE'),('method','FBM'),('product_id','bad'),('reference_id','bad'),('strategy','PRIVATE_LABEL'),('observed_on','2026-01-01'),('daily_orders',0),('payout_days',181),('price','0'),('output_vat_percent','101')])
def test_bad_scope(field,value):
    assert run(change=lambda a,q,ch,r,c,k:c.update({field:value}))['finance'] is None

def test_missing_compliance():
    assert run(change=lambda a,q,ch,r,c,k:ch.pop())['finance'] is None

def test_excluded():
    x=run(change=lambda a,q,ch,r,c,k:a[-1][a[4]][0].update(category='PET_FOOD',intended_ingestion=True))
    assert x['status']=='REJECT' and x['finance'] is None

def test_capital():
    x=run(budget=500); assert x['status']=='DEFER' and x['reason']=='CAPITAL_LIMIT'

def test_loss():
    x=run(change=lambda a,q,ch,r,c,k:c.update(price='5')); assert x['status']=='REJECT'

def test_no_double_count():
    x=run(); y=run(change=lambda a,q,ch,r,c,k:c.update(software='20'))
    assert D(x['base']['profit'])-D(y['base']['profit'])==10
    assert D(y['base']['peak_cash_committed_eur'])-D(x['base']['peak_cash_committed_eur'])==10

def test_comparison():
    d=report(); assert len(d['cases'])==12
    assert all(x['offline_preference']['method']=='FBM' and x['offline_preference']['strategy']=='GENERIC' for x in d['comparisons'])
    assert all(not x['commercial_recommendation_allowed'] for x in d['comparisons'])

def test_untrusted_summary():
    m,r,t,c,claims=strategy_fixture(); x=integrated_compare(m,r,t,c,claims,{},as_of=AS_OF)
    assert x['comparison_status']=='DEFER' and x['offline_preference'] is None
