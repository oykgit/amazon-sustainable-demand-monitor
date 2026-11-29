import copy
import pytest
import phase32h_verify as h

@pytest.fixture(scope='module')
def evidence():
    return [m.demo() for m in (h.a,h.b,h.c,h.d,h.e,h.f)],h.g.research()

def test_consolidated():
    r=h.verify()
    assert r['status']=='PASS' and r['checks_passed']==r['checks_total']==28
    assert r['production_ready'] is False and r['purchases_enabled'] is False

@pytest.mark.parametrize('field,value,check',[
    ('live_authorized',True,'safety_flags'),
    ('network_requests',1,'safety_flags'),
    ('network_requests',False,'safety_flags'),
    ('profitability_verified',True,'no_verified_claims'),
    ('counts',{},'dashboard_counts'),
    ('assessed',7,'dashboard_counts'),
])
def test_report_tampering(evidence,field,value,check):
    reports,dashboard=copy.deepcopy(evidence); dashboard[field]=value
    assert h.evaluate(reports,dashboard)[check] is False

def test_score_tampering(evidence):
    reports,dashboard=copy.deepcopy(evidence)
    reports[-1]['cases']['stable']['historical_score']=100
    assert not h.evaluate(reports,dashboard)['score_components']

def test_priority_tampering(evidence):
    reports,dashboard=copy.deepcopy(evidence); dashboard['rows'].reverse()
    assert not h.evaluate(reports,dashboard)['decision_priority']

def test_chart_tampering(evidence):
    reports,dashboard=copy.deepcopy(evidence); dashboard['rows'][0]['price_history'][0]['month']='2099-01'
    assert not h.evaluate(reports,dashboard)['chart_month_alignment']

def test_rejection_tampering(evidence):
    reports,dashboard=copy.deepcopy(evidence); reports[-1]['cases']['declining_price']['screening_candidate']=True
    assert not h.evaluate(reports,dashboard)['hard_rejection']

def test_socket_guard(monkeypatch):
    import socket
    def connect():
        with socket.socket() as s: s.connect(('127.0.0.1',1))
    monkeypatch.setattr(h.a,'demo',connect)
    with pytest.raises(RuntimeError,match='Offline socket'): h.verify()
