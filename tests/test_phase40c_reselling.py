import pytest
from phase40c_reselling import fixtures, screen, report
from phase40a_orchestration import SAFETY

@pytest.fixture(scope='module')
def demo(): return report()

@pytest.mark.parametrize('market',['IE','UK'])
def test_counts(demo,market):
    lane=next(l for l in demo['lanes'] if l['market']==market)
    assert lane['counts']=={'ENRICHMENT_QUEUE':4,'REJECTED':6,'REVIEW_REQUIRED':2}
    assert lane['duplicates_removed']==2

@pytest.mark.parametrize('suffix,status,reason',[('A','ENRICHMENT_QUEUE',None),('B','REJECTED','PACK_CONFLICT'),('C','REVIEW_REQUIRED','SOURCE_COST_UNKNOWN'),('D','REJECTED','PRELIMINARY_BUDGET_EXCEEDED'),('E','REJECTED','NONPOSITIVE_PRE_FEE_SPREAD'),('F','ENRICHMENT_QUEUE',None)])
@pytest.mark.parametrize('market',['IE','UK'])
def test_decisions(demo,market,suffix,status,reason):
    lane=next(l for l in demo['lanes'] if l['market']==market)
    rows=[r for r in lane['assessments'] if r['source_ref'].endswith(suffix)]
    assert len(rows)==2
    for r in rows:
        assert r['status']==status
        if reason: assert reason in r['reasons']
        else: assert not r['reasons']

@pytest.mark.parametrize('change,reason',[({'moq':None},'MOQ_UNKNOWN_OR_INVALID'),({'moq':True},'MOQ_UNKNOWN_OR_INVALID'),({'availability':'OUT_OF_STOCK'},'SOURCE_NOT_ELIGIBLE'),({'buying_option':'AUCTION'},'SOURCE_NOT_ELIGIBLE'),({'observed_at':'2026-11-25T10:00:00Z'},'SOURCE_STALE'),({'observed_at':'2026-11-29T10:00:00Z'},'SOURCE_FUTURE'),({'brand':None},'BRAND_UNKNOWN'),({'gtin':None},'GTIN_UNKNOWN'),({'price':{'currency':'GBP','value':'8.00'}},'SOURCE_COST_UNKNOWN'),({'price':{'currency':'EUR','value':'8.001'}},'SOURCE_PRICE_PRECISION')])
def test_review(change,reason):
    rows,d,s=fixtures('IE'); a=next(iter(s)); s[a]=[dict(s[a][0],**change)]
    r=screen('IE',rows,d,s)['assessments'][0]
    assert r['status']=='REVIEW_REQUIRED' and reason in r['reasons']

def test_conflicting_source():
    rows,d,s=fixtures('IE'); a=next(iter(s)); v=s[a][0]; s[a]=[v,dict(v,moq=11)]
    r=screen('IE',rows,d,s)['assessments'][0]; assert r['status']=='REVIEW_REQUIRED' and 'SOURCE_CONFLICT' in r['reasons']

def test_missing_source():
    rows,d,s=fixtures('IE'); a=next(iter(s)); del s[a]
    r=screen('IE',rows,d,s)['assessments'][0]; assert 'SOURCE_MISSING' in r['reasons']

def test_destination_identity():
    rows,d,s=fixtures('IE'); a=next(iter(d)); d[a][0]['catalogue']['pack_count']=2
    assert 'DESTINATION_IDENTITY_MISMATCH' in screen('IE',rows,d,s)['assessments'][0]['reasons']

def test_missing_destination():
    rows,d,s=fixtures('IE'); a=next(iter(d)); del d[a]
    assert screen('IE',rows,d,s)['assessments'][0]['status']=='REVIEW_REQUIRED'

def test_cross_border():
    rows,d,s=fixtures('IE'); a=next(iter(s)); s[a]=[dict(s[a][0],marketplace='UK',price={'currency':'GBP','value':'8.00'},shipping_quote={'currency':'GBP','value':'2.00'})]
    r=screen('IE',rows,d,s,gbp_to_eur='1.20')['assessments'][0]
    assert r['status']=='REVIEW_REQUIRED' and r['pre_fee_spread'] is None and r['illustrative_commitment_eur']=='120.00'

def test_missing_fx():
    rows,d,s=fixtures('UK'); r=screen('UK',rows,d,s)['assessments'][0]; assert 'FX_REQUIRED' in r['reasons']

def test_budget_boundary():
    rows,d,s=fixtures('IE'); a=next(iter(s)); s[a]=[dict(s[a][0],moq=40)]
    assert screen('IE',rows,d,s,budget=500)['assessments'][0]['status']=='ENRICHMENT_QUEUE'
    assert screen('IE',rows,d,s,budget=500,reserve=21)['assessments'][0]['status']=='REJECTED'

def test_unknown_target():
    rows,d,s=fixtures('IE'); s['B40B000004']=[]
    with pytest.raises(ValueError,match='UNDISCOVERED_TARGET'): screen('IE',rows,d,s)

@pytest.mark.parametrize('provider',['keepa','dataforseo','amazon_official','authorized_feed'])
def test_provider_block(provider):
    assert screen('IE',None,None,None,provider=provider)['status']=='BLOCKED'

def test_safety(demo):
    for r in [demo,*demo['lanes'],*demo['blocked_provider_routes'],*[r for l in demo['lanes'] for r in l['assessments']]]:
        assert all(r[k]==v for k,v in SAFETY.items())

def test_socket_guard(monkeypatch):
    import socket
    def blocked(*a,**k): raise AssertionError('network')
    monkeypatch.setattr(socket,'socket',blocked); monkeypatch.setattr(socket,'getaddrinfo',blocked)
    assert report()['counts']['ENRICHMENT_QUEUE']==8

def test_source_reuse():
    rows,d,s=fixtures('IE'); a,b=s.keys(); s[b]=[dict(s[b][0],ref=s[a][0]['ref'])]
    result=screen('IE',rows,d,s)
    assert all(r['status']!='ENRICHMENT_QUEUE' for r in result['assessments'] if r['source_ref']==s[a][0]['ref'])

def test_explicit_catalogue():
    with pytest.raises(ValueError,match='EXPLICIT_CATALOGUE_REQUIRED'): screen('IE',None,{}, {})
