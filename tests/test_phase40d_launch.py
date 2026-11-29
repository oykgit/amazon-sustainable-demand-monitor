import copy
import socket
import pytest
from phase40d_launch import screen, fixtures, report, design_id
from phase40a_orchestration import SAFETY

@pytest.fixture
def uk():
    rows,data=fixtures('UK'); key=next(iter(data)); return rows,data,key

def first(uk, **kw):
    rows,data,key=uk
    return next(a for a in screen('UK',rows,data,**kw)['assessments'] if (a['category'],a['keyword'])==key)

def quote(uk): return uk[1][uk[2]]['quotes'][0]

def test_report():
    r=report(); assert r['assessments']==8 and r['counts']=={'REVIEW_REQUIRED':3,'REJECTED':4,'ENRICHMENT_QUEUE':1}
    assert len(r['blocked_provider_routes'])==8

def test_candidate(uk):
    a=first(uk); assert a['status']=='ENRICHMENT_QUEUE' and not a['profitability_verified'] and not a['historical_demand_verified']
    assert a['quotes'][0]['cash_eur']=='300.00'
    assert a['seller_summary']['qualifying_seller_count']==15
    assert a['brand_summary']['private_label_fba_count']==15

def test_irish():
    r=screen('IE',*fixtures('IE')); a=r['assessments'][0]; assert a['status']=='REVIEW_REQUIRED' and 'IRISH_PRICE_FLOOR_UNCALIBRATED' in a['reasons']; assert a['quotes'][0]['cash_eur']=='250.00'

@pytest.mark.parametrize('provider',['authorized_feed','keepa','amazon_official','dataforseo'])
def test_blocked(provider): assert screen('UK',None,None,provider=provider)['status']=='BLOCKED'

@pytest.mark.parametrize('field,value,flag',[('moq',500,'ACQUISITION_BUDGET_EXCEEDED'),('weight_g',12001,'PARCEL_WEIGHT_EXCEEDED'),('length_mm',451,'PARCEL_DIMENSIONS_EXCEEDED'),('business_identity','FAIL','BUSINESS_IDENTITY_FAIL'),('ip_clearance','FAIL','IP_CLEARANCE_FAIL'),('product_compliance','FAIL','PRODUCT_COMPLIANCE_FAIL'),('prototype_test','FAIL','PROTOTYPE_TEST_FAIL')])
def test_hard(uk,field,value,flag):
    quote(uk)[field]=value; a=first(uk); assert a['status']=='REJECTED' and flag in a['quotes'][0]['hard_flags']

@pytest.mark.parametrize('field,value,flag',[('moq',None,'MOQ_UNKNOWN'),('lead_days',31,'LONG_LEAD_TIME'),('freight',None,'MANUFACTURING_COST_INCOMPLETE'),('fx_eur_per_currency',None,'FX_EVIDENCE_INCOMPLETE'),('fx_observed_at',None,'FX_EVIDENCE_INCOMPLETE'),('observed_at','2026-11-27T06:00:00Z','STALE_QUOTE'),('prototype_test','UNKNOWN','PROTOTYPE_TEST_UNKNOWN'),('delivery_evidence','UNKNOWN','DELIVERY_EVIDENCE_UNKNOWN')])
def test_review(uk,field,value,flag):
    quote(uk)[field]=value; a=first(uk); assert a['status']=='REVIEW_REQUIRED' and flag in a['quotes'][0]['reasons']

@pytest.mark.parametrize('field,value',[('market','IE'),('currency','EUR'),('design_id','other'),('keyword','unrelated'),('moq',True),('unit_cost','0'),('observed_at','2026-11-30T06:00:00Z'),('fx_observed_at','2026-11-30T06:00:00Z'),('ip_clearance','MAYBE')])
def test_invalid(uk,field,value):
    quote(uk)[field]=value
    with pytest.raises(ValueError): first(uk)

def test_budget_boundary(uk):
    assert first(uk,budget=600,reserve=50)['status']=='ENRICHMENT_QUEUE'
    assert first(uk,budget=599,reserve=50)['status']=='REJECTED'

def test_duplicate(uk):
    uk[1][uk[2]]['quotes'].append(copy.deepcopy(quote(uk))); assert len(first(uk)['quotes'])==1

def test_conflict(uk):
    uk[1][uk[2]]['quotes'].append(dict(quote(uk),moq=31)); a=first(uk); assert a['status']=='REVIEW_REQUIRED' and a['quotes'][0]['reasons']==['CONFLICTING_QUOTE']

def test_missing_niche(uk):
    del uk[1][uk[2]]; assert 'NICHE_EVIDENCE_MISSING' in first(uk)['reasons']

def test_unknown_niche(uk):
    uk[1][('office','unknown product')]={}
    with pytest.raises(ValueError): first(uk)

def test_design_link(uk):
    rec=uk[1][uk[2]]; rec['design']['theme']='SIZE'; quote(uk)['design_id']=design_id(rec['design']); assert 'DESIGN_EVIDENCE_NOT_LINKED' in first(uk)['reasons']

def test_design_absent(uk):
    rec=uk[1][uk[2]]; rec['design']=None; rec['quotes']=[]; assert 'NEW_DESIGN_MISSING' in first(uk)['reasons']

def test_reference_link(uk):
    rec=uk[1][uk[2]]; old=rec['listings'][0]['asin']; new='B999999999'; rec['listings'][0]['asin']=new
    for a in rec['complaints']:
        if a['asin']==old: a['asin']=new
    rec['visual']['compared_asins'][0]=new
    assert 'REFERENCE_ASIN_NOT_IN_SNAPSHOT' in first(uk)['reasons']

def test_no_network(monkeypatch):
    def fail(*a,**k): raise AssertionError('network')
    monkeypatch.setattr(socket,'socket',fail); monkeypatch.setattr(socket,'getaddrinfo',fail)
    assert report()['assessments']==8

def test_safety():
    def walk(v):
        if isinstance(v,dict):
            for k,x in v.items():
                if k in SAFETY: assert type(x)==type(SAFETY[k]) and x==SAFETY[k]
                walk(x)
        elif isinstance(v,list):
            for x in v: walk(x)
    walk(report())
