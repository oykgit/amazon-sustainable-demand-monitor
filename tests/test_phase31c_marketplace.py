import pytest
from phase31c_marketplace import route, process, demo, MARKETS
from phase31a_providers import PROVIDERS, CAPABILITIES, MODES

@pytest.mark.parametrize('p',PROVIDERS)
@pytest.mark.parametrize('m',MARKETS)
@pytest.mark.parametrize('c',sorted(CAPABILITIES))
@pytest.mark.parametrize('e',sorted(MODES))
def test_route(p,m,c,e):
    r=route(p,m,c,e)
    assert (r['domain'],r['currency'])==MARKETS[m]
    assert r['route_allowed']==(p=='synthetic')
    assert not r['live_authorized'] and r['network_requests']==0

@pytest.mark.parametrize('e', sorted(MODES))
def test_empty(e):
    r=process([],engine=e)
    assert all(x['observations']==0 for x in r['markets'].values())

@pytest.mark.parametrize('p',[p for p in PROVIDERS if p!='synthetic'])
def test_block(p):
    with pytest.raises(ValueError): process([],provider=p)

@pytest.mark.parametrize('rows',[None,{},[None]*1001])
def test_bad_batch(rows):
    with pytest.raises(ValueError): process(rows)

def test_demo():
    r=demo(); assert r['input_count']==6 and r['invalid_count']==2 and r['duplicates_removed']==1
    assert r['markets']['UK']['observations']==2 and r['markets']['IE']['observations']==1
    assert r['markets']['UK']['catalogue_unique']==1 and r['markets']['IE']['catalogue_unique']==1
    assert r['markets']['UK']['availability']=={'IN_STOCK':1,'OUT_OF_STOCK':1}
    assert r['markets']['IE']['availability']=={'UNKNOWN':1}
    assert not r['cross_market_identity_verified'] and not r['fx_verified']
    assert not r['live_authorized'] and not r['purchases_enabled']
    assert r['database_writes']==r['paid_calls']==r['network_requests']==r['verified_opportunities']==0

def test_bad_envelope():
    r=process([None,{}, {'catalogue':{},'domain':'amazon.ie','currency':'EUR','availability':'UNKNOWN'}])
    assert r['invalid_count']==3
