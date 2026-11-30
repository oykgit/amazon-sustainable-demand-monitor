import pytest
from decimal import Decimal as D
from copy import deepcopy
import phase40completion_a as a

@pytest.fixture(scope='module')
def report():return a.report()

@pytest.fixture(scope='module')
def favorable():
    r,c,p=a.make_context('IE','RESELLING',dict(brand='Fixture',model='M1',variant='Standard',pack_count=1,gtin='4006381333931'),'FIX-POS','B40B000001','45.00',20,'2.00','0.50',budget=1000)
    p['fixed_overhead']='10.00'
    i=dict(market='IE',engine='RESELLING',reference_asin='B40B000001',source_ref='FIX-POS',design_id=None)
    return r,c,p,i

def test_counts(report):
    assert len(report['opportunities'])==9
    assert report['method_counts']=={'Rejected':18}

def test_identity_unique(report):
    ids=[(x['identity']['market'],x['identity']['engine'],x['identity']['reference_asin'],x['identity']['source_ref']) for x in report['opportunities']]
    assert len(set(ids))==9

@pytest.mark.parametrize('i',range(9))
def test_financial_reconciliation(report,i):
    o=report['opportunities'][i]; assert {x['method'] for x in o['methods']}=={'FBA','FBM'}
    for x in o['methods']:
        assert D(x['gross_revenue'])==min(D(o['price_evidence']['current']),D(o['price_evidence']['historical']))
        assert D(x['before_operating'])==D(x['net_revenue'])-D(x['fee_net'])-D(x['landed_per_pack'])-D(x['fulfilment_net'])
        assert D(x['contribution_per_order'])==D(x['before_operating'])-D(x['operating_net'])
        assert len(x['stress_cash'])==len(x['stress_scenarios'])==10
        for name,c in x['stress_cash'].items():
            assert c is not None
            assert D(c['peak_funding_gap_eur'])==max(D(0),D(c['peak_cash_committed_eur'])-D(x['available_eur']))
            assert c['sold_orders']<=x['stress_scenarios'][name]['stressed_orders']

def test_launch_proxy(report):
    o=next(x for x in report['opportunities'] if x['identity']['engine']=='FBA_LAUNCH')
    assert o['identity']['design_id'] and len(o['identity']['design_id'])==64
    assert all('REFERENCE_ASIN_FINANCIAL_PROXY_NOT_NEW_DESIGN_IDENTITY' in x['reasons'] for x in o['methods'])
    assert 'FBA_LAUNCH_FBM_COMPARISON_ONLY' in next(x for x in o['methods'] if x['method']=='FBM')['reasons']
    assert o['synthetic_input_trace']['policy']['fixed_overhead']=='150.00'

def test_positive_control(favorable):
    r,c,p,i=favorable; out=a.evaluate(r,c,p,identity=i)
    assert all(x['financial_decision']=='Candidate' for x in out['methods'])
    assert out['status']=='REVIEW_REQUIRED' and all(x['decision']=='Review' for x in out['methods'])

def test_fbm_preferred_control(favorable):
    r,c,p,i=deepcopy(favorable)
    for s in c['schedules']:
        if s['method']=='FBM':
            for t in s['tiers']:t['charge']='0.50'
    out=a.evaluate(r,c,p,identity=i); methods={x['method']:x for x in out['methods']}
    assert D(methods['FBM']['contribution_per_order'])>D(methods['FBA']['contribution_per_order'])
    assert out['status']=='REVIEW_REQUIRED'

@pytest.mark.parametrize('k,v',[('market','UK'),('engine','FBA_LAUNCH'),('reference_asin','B40B000002'),('source_ref','FIX-OTHER')])
def test_wrong_identity(favorable,k,v):
    r,c,p,i=favorable
    with pytest.raises(ValueError,match='FINANCIAL_IDENTITY_MISMATCH'):a.evaluate(r,c,p,identity=dict(i,**{k:v}))

@pytest.mark.parametrize('prior,expected',[('REJECTED','REJECTED'),('REVIEW_REQUIRED','REVIEW_REQUIRED')])
def test_upstream_gate(favorable,prior,expected):
    r,c,p,i=favorable; out=a.evaluate(r,c,p,identity=i,prior=prior)
    assert out['status']==expected and not out['methods']

def test_missing_fee(favorable):
    r,c,p,i=deepcopy(favorable);c['fee']=None
    out=a.evaluate(r,c,p,identity=i)
    assert out['status']=='REVIEW_REQUIRED'
    assert all(x['contribution_per_order'] is None for x in out['methods'])

def test_missing_fbm_quote(favorable):
    r,c,p,i=deepcopy(favorable);c['extras']=[x for x in c['extras'] if x['method']=='FBA']
    out=a.evaluate(r,c,p,identity=i);x=next(x for x in out['methods'] if x['method']=='FBM')
    assert x['contribution_per_order'] is None and x['decision']=='Review'

def test_safety(report):
    def walk(v):
        if isinstance(v,dict):
            for k,x in v.items():
                if k in a.SAFETY:assert type(x)==type(a.SAFETY[k]) and x==a.SAFETY[k]
                walk(x)
        elif isinstance(v,list):
            for x in v:walk(x)
    walk(report)

def test_no_network(monkeypatch,favorable):
    import socket
    def blocked(*args,**kwargs):raise AssertionError('Network prohibited')
    monkeypatch.setattr(socket,'socket',blocked);monkeypatch.setattr(socket,'getaddrinfo',blocked)
    r,c,p,i=favorable;assert a.evaluate(r,c,p,identity=i)['status']=='REVIEW_REQUIRED'
