import pytest
import phase31h_verify as v

def test_consolidated():
    r=v.verify(); assert r['status']=='PASS'; assert r['checks_passed']==r['checks_total']==17
    assert r['production_ready'] is False and r['live_authorized'] is False and r['purchases_enabled'] is False

@pytest.mark.parametrize('field,value', [('network_requests',1),('paid_calls',1),('database_writes',1),('verified_opportunities',1),('live_authorized',True),('purchases_enabled',True),('profitability_verified',True),('demand_verified',True)])
def test_fail_closed(monkeypatch,field,value):
    original=v.g.research
    monkeypatch.setattr(v.g,'research',lambda:dict(original(),**{field:value}))
    assert v.verify()['status']=='FAIL'

def test_filter_regression(monkeypatch):
    monkeypatch.setattr(v.g,'filtered',lambda report,decision:report['rows'])
    assert v.verify()['status']=='FAIL'
