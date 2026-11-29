import pytest
from decimal import Decimal as D
from copy import deepcopy
from functools import lru_cache
import phase40e_enrichment as e

@lru_cache(None)
def report(): return e.report()

@pytest.mark.parametrize('current,historical,expected',[('20','18','18.00'),('17','20','17.00'),('20','20','20.00'),('20','18.999','18.99')])
def test_price(current,historical,expected):assert str(e.price_link(current,historical))==expected

@pytest.mark.parametrize('value',[None,True,'NaN','Infinity','-1','0'])
def test_invalid_price(value):
    with pytest.raises((ValueError,ArithmeticError)):e.price_link('20',value)

def args():
    a='B40B000001'
    return dict(market='IE',engine='RESELLING',current='20',history_by_asin=e.hist_fixture('IE',[a]),reference_asins=[a],landed='7',quantity=20,initial='140',setup='0',lead=7)

@pytest.mark.parametrize('change',[{'prior_status':'REJECTED'},{'prior_status':'REVIEW_REQUIRED'},{'history_by_asin':{}},{'reference_asins':[]},{'initial':'139'},{'quantity':True},{'current':None}])
def test_gates(change):
    a=args(); a.update(change); r=e.evaluate(**a); assert r['status']==('REJECTED' if change.get('prior_status')=='REJECTED' else 'REVIEW_REQUIRED');assert r['financial'] is None

@pytest.mark.parametrize('field,value',[('asin','B40B000002'),('market','UK')])
def test_wrong_history(field,value):
    a=args(); a['history_by_asin'][a['reference_asins'][0]][0][field]=value
    assert e.evaluate(**a)['financial'] is None

def test_sparse():
    a=args(); key=a['reference_asins'][0];a['history_by_asin'][key]=a['history_by_asin'][key][:4];assert e.evaluate(**a)['financial'] is None

def test_weak_history():
    a=args();
    for r in a['history_by_asin'][a['reference_asins'][0]]:
        if r['kind']=='SALES_RANK':r['value']=20000
    assert e.evaluate(**a)['status']=='REJECTED'

def test_report_counts():
    r=report(); assert len(r['assessments'])==9;assert r['counts']=={'REJECTED':9}

def test_unique_scope():
    rows=report()['assessments'];keys=[(r['market'],r['engine'],r.get('asin',r.get('design_id')),r['source_ref']) for r in rows];assert len(set(keys))==9

@pytest.mark.parametrize('i',range(9))
def test_linked_financial(i):
    r=report()['assessments'][i]; f=r['financial']; assert f and len(f)==11
    assert D(r['linked_price'])==min(D(r['current_price']),*(D(x['conservative_price']) for x in r['history']))
    assert f['baseline']['price']==r['linked_price'];assert D(f['severe']['price'])<D(f['baseline']['price']); assert D(f['severe']['landed'])>=D(f['baseline']['landed'])
    assert r['status']=='REJECTED'; assert r['verified_opportunities']==0

def test_launch():
    r=next(r for r in report()['assessments'] if r['engine']=='FBA_LAUNCH');assert r['design_id']; assert 'REFERENCE_HISTORY_NOT_NEW_DESIGN_DEMAND' in r['reasons'];assert 'FBA_BASELINE_FLOOR' in r['reasons'];assert r['financial']['baseline']['fixed_overhead_including_setup']=='150.00'

def test_arithmetic():
    b=report()['assessments'][0]['financial']['baseline'];assert D(b['before_operating'])==D(b['net_revenue'])-D(b['fee_cash'])-D(b['landed'])-D(b['fulfilment']);assert D(b['earnings'])==D(b['unit_contribution'])*b['orders']-D(b['fixed_overhead_including_setup'])

def test_no_network(monkeypatch):
    import socket
    def blocked(*a,**k):raise AssertionError('network')
    monkeypatch.setattr(socket,'socket',blocked);monkeypatch.setattr(socket,'getaddrinfo',blocked)
    r=e.report();assert r['network_requests']==0 and r['purchases_enabled'] is False

def test_positive_still_review():
    a=args();a.update(landed='1',initial='20',current='80');
    for x in a['history_by_asin'][a['reference_asins'][0]]:
        if x['kind']=='PRICE':x['value']='80'
    r=e.evaluate(**a);assert r['status'] in ('REVIEW_REQUIRED','REJECTED');assert 'PRODUCT_SPECIFIC_COST_EVIDENCE_REQUIRED' in r['reasons']
