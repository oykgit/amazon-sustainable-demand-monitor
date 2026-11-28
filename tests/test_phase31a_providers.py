import pytest
from phase31a_providers import plan, report, PROVIDERS, CAPABILITIES, MODES

@pytest.mark.parametrize('provider', sorted(PROVIDERS))
@pytest.mark.parametrize('market', ['UK','IE'])
@pytest.mark.parametrize('capability', sorted(CAPABILITIES))
@pytest.mark.parametrize('engine', sorted(MODES))
def test_every_plan_fails_closed(provider,market,capability,engine):
    r=plan(provider,market,capability,engine,environ={'KEEPA_API_KEY':'secret-test','RESEARCH_PROVIDER_NETWORK_ENABLED':'true','RESEARCH_PROVIDER_MAX_DAILY_REQUESTS':'100'})
    assert r['live_authorized'] is False
    assert r['network_requests']==r['paid_calls']==r['database_writes']==0
    assert r['purchases_enabled'] is False
    assert not r['historical_demand_verified'] and not r['amazon_sales_verified']
    assert 'secret-test' not in str(r)

@pytest.mark.parametrize('args',[('bad','UK','offers','RESELLING'),('keepa','US','offers','RESELLING'),('keepa','UK','bad','RESELLING'),('keepa','UK','offers','bad')])
def test_invalid(args):
    with pytest.raises(ValueError): plan(*args)

def test_keepa_scope():
    assert plan('keepa','UK','history','RESELLING',environ={})['status']=='PAID_ACCESS_DISABLED'
    assert plan('keepa','IE','history','RESELLING')['status']=='UNVERIFIED_SCOPE'

def test_feed_scope():
    assert plan('authorized_feed','IE','offers','RESELLING')['status']=='PERMISSION_REVIEW_REQUIRED'
    assert plan('authorized_feed','UK','history','RESELLING')['status']=='UNVERIFIED_SCOPE'

def test_report():
    r=report()
    assert r['plans_evaluated']==80
    assert r['counts']=={'SYNTHETIC_CONTRACT_ONLY':16,'PERMISSION_REVIEW_REQUIRED':4,'PAID_ACCESS_DISABLED':6,'UNVERIFIED_SCOPE':54}
    assert r['verified_opportunities']==0
