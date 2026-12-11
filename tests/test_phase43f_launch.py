import pytest
from phase43f_launch import assess, compare, fixture, comparison_fixture, report, fingerprint, ROUTES, COMMON, CHECKS
from phase43a_foundation import STRATEGIES, METHODS
from phase43b_strategy import AS_OF
from decimal import Decimal as D


def run(change=None,market='UK',strategy='GENERIC',method='FBA',route_name=None,**extra):
    a,q,ch,r,c,claim,route,k=fixture(market,strategy,method,route_name)
    if change: change(a,q,ch,r,c,claim,route,k)
    return assess(a,q,ch,r,c,claim,route,**dict(k,**extra))

@pytest.mark.parametrize('market',['UK','IE'])
@pytest.mark.parametrize('strategy',STRATEGIES)
@pytest.mark.parametrize('method,route_name',[(m,r) for m in METHODS for r in ROUTES[m]])
def test_launch_paths(market,strategy,method,route_name):
    x=run(market=market,strategy=strategy,method=method,route_name=route_name)
    assert x['status']=='OFFLINE_LAUNCH_PLAN'
    assert x['route']['route']==route_name
    assert x['pricing']['currency']==('GBP' if market=='UK' else 'EUR')
    assert x['pricing']['illustrative_price']==('29.17' if market=='UK' else '35.00')
    assert not x['launch_ready'] and not x['owner_approval_verified'] and x['purchase_quantity']==0
    assert not x['commercial_recommendation_allowed'] and not x['purchases_enabled']
    p=x['plan']; ids=[t['id'] for t in p]
    assert ids.index('owner')<ids.index('purchase')<ids.index('launch')<ids.index('monitor')
    assert all(not t['execution_allowed'] for t in p)
    assert all(t['depends_on']==([ids[i-1]] if i else []) for i,t in enumerate(p))
    assert ('brand' in ids)==(strategy=='PRIVATE_LABEL')
    assert ('authenticity' in ids)==(strategy=='BRANDED_RESELLING')
    assert ('generic_identity' in ids)==(strategy=='GENERIC')

@pytest.mark.parametrize('field,value',[('market','IE'),('strategy','PRIVATE_LABEL'),('method','FBM'),('product_id','other'),('reference_id','other'),('revision','old'),('quote_fingerprint','bad'),('cost_fingerprint','bad'),('inventory_country','IE'),('supplier_country','ZZ'),('quantity',100),('quantity',True),('lead_days',99),('market_currency','USD'),('kind','VERIFIED'),('route','THIRD_PARTY_FBM'),('observed_on','2025-01-01'),('observed_on','2026-12-12'),('valid_until','2025-01-01'),('service_country','IE'),('service_id','REAL'),('source',''),('fx_date','2025-01-01'),('eur_per_market_currency','0'),('freight','999'),('preparation','999'),('fulfilment','999'),('storage_batch','999')])
def test_invalid_route(field,value):
    x=run(lambda a,q,ch,r,c,claim,route,k:route.update({field:value}))
    assert x['status']=='DEFER' and not x['plan'] and x['purchase_quantity']==0

@pytest.mark.parametrize('check',COMMON+CHECKS['SUPPLIER_TO_FBA'])
@pytest.mark.parametrize('state',['FAIL','UNKNOWN','MISSING'])
def test_route_checks(check,state):
    def change(a,q,ch,r,c,claim,route,k):
        if state=='MISSING': route['checks'].pop(check)
        else: route['checks'][check]=state
    x=run(change); assert x['status']==('REJECT' if state=='FAIL' else 'DEFER') and not x['plan']

@pytest.mark.parametrize('change,status',[
    (lambda a,q,ch,r,c,claim,route,k: ch.pop(),'DEFER'),
    (lambda a,q,ch,r,c,claim,route,k: a[-1][a[4]][0].update(category='PET_FOOD',intended_ingestion=True),'REJECT'),
    (lambda a,q,ch,r,c,claim,route,k: c.update(price='5'),'REJECT'),
    (lambda a,q,ch,r,c,claim,route,k: claim.update(months=11),'DEFER'),
    (lambda a,q,ch,r,c,claim,route,k: claim.update(sustained=False),'REJECT'),
    (lambda a,q,ch,r,c,claim,route,k: claim.update(kind='VERIFIED'),'DEFER'),
    (lambda a,q,ch,r,c,claim,route,k: q.clear(),'DEFER'),
    (lambda a,q,ch,r,c,claim,route,k: route.update(owner_approved=True),'DEFER'),
    (lambda a,q,ch,r,c,claim,route,k: route['checks'].update(fake='PASS'),'DEFER'),
])
def test_upstream_and_authority(change,status):
    x=run(change); assert x['status']==status and not x['plan'] and not x['launch_ready']

def test_capital(): assert run(budget=500)['status']=='DEFER'
def test_future_market(): assert run(market='US')['status']=='DEFER'
def test_eur_rate(): assert run(lambda a,q,ch,r,c,claim,route,k:route.update(eur_per_market_currency='1.2'),market='IE')['status']=='DEFER'
def test_no_trust_supplied_finance():
    x=run(lambda a,q,ch,r,c,claim,route,k:claim.update(finance={'fake':1}))
    assert x['status']=='OFFLINE_LAUNCH_PLAN' and x['finance']['base_profit']=='561.00'

@pytest.mark.parametrize('market',['UK','IE'])
@pytest.mark.parametrize('strategy',STRATEGIES)
@pytest.mark.parametrize('method',METHODS)
def test_route_comparison(market,strategy,method):
    x=compare(*comparison_fixture(market,strategy,method),as_of=AS_OF)
    assert x['status']=='OFFLINE_ROUTE_PREFERENCE' and x['offline_preference']==ROUTES[method][0]
    assert not x['launch_ready'] and x['purchase_quantity']==0

def test_other_route_can_win():
    a,alts,claim=comparison_fixture(); q,ch,rv,c,route,kw=alts[ROUTES['FBA'][1]]
    c['fulfilment']='2'; route.update(fulfilment='2',cost_fingerprint=fingerprint(c))
    assert compare(a,alts,claim,as_of=AS_OF)['offline_preference']==ROUTES['FBA'][1]

def test_missing_route():
    a,alts,claim=comparison_fixture(); alts.pop(ROUTES['FBA'][1]); assert compare(a,alts,claim,as_of=AS_OF)['offline_preference'] is None

def test_unresolved_route():
    a,alts,claim=comparison_fixture(); alts[ROUTES['FBA'][1]][4]['checks']['tracking']='UNKNOWN'; assert compare(a,alts,claim,as_of=AS_OF)['reason']=='UNRESOLVED_ROUTE'

def test_tied_routes():
    a,alts,claim=comparison_fixture(); q,ch,rv,c,route,kw=alts[ROUTES['FBA'][1]]
    c['fulfilment']='3'; route.update(fulfilment='3',cost_fingerprint=fingerprint(c)); assert compare(a,alts,claim,as_of=AS_OF)['reason']=='TIED_ROUTES'

def test_all_routes_rejected():
    a,alts,claim=comparison_fixture()
    for x in alts.values(): x[4]['checks']['tracking']='FAIL'
    assert compare(a,alts,claim,as_of=AS_OF)['status']=='REJECT'

def test_report():
    x=report(); assert len(x['cases'])==24 and len(x['comparisons'])==12
    assert all(not r['launch_ready'] and r['purchase_quantity']==0 for r in x['cases']+x['comparisons'])
