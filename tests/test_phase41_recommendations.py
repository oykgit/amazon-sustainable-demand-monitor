import pytest
from copy import deepcopy
from decimal import Decimal as D
import phase41_recommendations as p

@pytest.fixture(scope='module')
def inputs():return p.financial_report(),p.evidence_index()
@pytest.fixture(scope='module')
def rows(inputs):return p.rank(*inputs)

def test_scope(rows):
    assert len(rows)==9 and sum(len(r['methods']) for r in rows)==18
    assert all(r['decision']=='Rejected' and r['purchase_quantity']==0 for r in rows)

def test_separate_weights():assert all(sum(w.values())==100 for w in p.WEIGHTS.values())

def test_coverage(rows):
    for r in rows:
        for m in r['methods']:
            s=m['score']; assert s['coverage']==sum(s['weights'][k] for k,v in s['components'].items() if v is not None)
            assert D(s['score'])<=s['coverage']<100

def test_competition(rows):
    for r in rows:
        if r['identity']['engine']=='RESELLING':
            assert r['competition']['distinct_sellers']==1 and not r['competition']['complete']
            assert all('COMPETITION_SAMPLE_INCOMPLETE' in m['reasons'] for m in r['methods'])
        else:assert r['competition']['scope']=='REFERENCE_NICHE'

def test_hashes(rows):
    for r in rows:
        assert not r['provenance']['authenticated']
        assert all(len(v)==64 for k,v in r['provenance'].items() if k.endswith('sha256'))

@pytest.mark.parametrize('change',['price','shipping','source','method','unsafe','promote','duplicate','missing','history'])
def test_tampering(inputs,change):
    f,e=deepcopy(inputs); o=f['opportunities'][0]; k=p.key(o['identity'])
    if change=='price':o['price_evidence']['linked']='100'
    elif change=='shipping':o['synthetic_input_trace']['logistics'][0]['freight']='0'
    elif change=='source':o['synthetic_input_trace']['offers'][0]['supplier_ref']='OTHER'
    elif change=='method':o['methods'][0]['currency']='GBP'
    elif change=='unsafe':f['purchases_enabled']=True
    elif change=='promote':o['methods'][0]['decision']='Candidate'
    elif change=='duplicate':f['opportunities'].append(o)
    elif change=='missing':f['opportunities'].pop()
    else:e[k]['history'][0]['asin']='OTHER'
    with pytest.raises(ValueError):p.rank(f,e)

def test_allocator_optimum():
    x=p.allocate(p.controls()); assert {r['id'] for r in x['selected']}=={'A20','B10'}
    assert D(x['reserved_peak_eur'])==600 and D(x['worst_case_earnings_eur'])==220

def test_budget_boundary():
    x=p.allocate(p.controls(),500,20); assert {r['id'] for r in x['selected']}=={'A20'}
    assert D(x['reserved_peak_eur'])<=400

def test_no_duplicate_group():
    x=p.allocate(p.controls(),1000,0); assert len({r['group'] for r in x['selected']})==len(x['selected'])

def test_empty():assert p.allocate([])['selected']==[]

def test_negative_earnings():
    a=p.controls()[0]; assert not p.allocate([dict(a,worst_earnings_eur=-1)])['selected']

def test_failed_gate():assert not p.allocate([p.controls()[-1]])['selected']

def test_duplicate_lot():
    a=p.controls()[0];
    with pytest.raises(ValueError):p.allocate([a,a])

@pytest.mark.parametrize('field,value',[('quantity',0),('quantity',True),('worst_cash_eur',0),('worst_cash_eur','NaN'),('method','OTHER')])
def test_invalid_lot(field,value):
    with pytest.raises(ValueError):p.allocate([dict(p.controls()[0],**{field:value})])

def test_no_network(monkeypatch,inputs):
    import socket
    def blocked(*args,**kwargs):raise AssertionError('Network prohibited')
    monkeypatch.setattr(socket,'socket',blocked);monkeypatch.setattr(socket,'getaddrinfo',blocked)
    assert len(p.rank(*inputs))==9
