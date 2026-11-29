import pytest
import socket
from phase40b_discovery import discover, expand, keyword, fixture, report, CATEGORIES, SAFETY

@pytest.mark.parametrize('bad',[None,42,'','desk','desk desk','123 456','desk / organizer','a the','a '*51,'desk\norganizer','one two three four five six seven eight nine'])
def test_invalid_keyword(bad):
    with pytest.raises(ValueError): keyword(bad)

def test_normalize(): assert keyword(' Compact  Drawer-Organizer ')=='compact drawer organizer'

def test_expansion():
    q=expand(tuple(CATEGORIES)); assert len(q)==18 and len({x['keyword'] for x in q})==18

@pytest.mark.parametrize('bad',[[],['unknown'],['office','office'], 'office',[{}]])
def test_category_validation(bad):
    with pytest.raises(ValueError): expand(bad)

@pytest.mark.parametrize('market',['IE','UK'])
@pytest.mark.parametrize('engine',['RESELLING','FBA_LAUNCH'])
def test_lane(market,engine):
    r=discover(market,engine); assert r['counts']=={'ENRICHMENT_QUEUE':2,'REVIEW_REQUIRED':1,'NO_RELEVANT_QUERY':1,'REJECT_CONFLICT':1}
    assert len(r['queries'])==18 and len(r['products'])==5
    assert len(r['niches'])==(4 if engine=='FBA_LAUNCH' else 0)
    assert all(x['market']==market and x['engine']==engine and not x['identity_verified'] for x in r['products'])
    assert r['excluded']=={'DUPLICATE_RECORD':1,'NON_ORGANIC_OR_UNKNOWN':1,'INVALID_ASIN':1,'MARKET_MISMATCH':1}

@pytest.mark.parametrize('provider',['authorized_feed','keepa','amazon_official','dataforseo'])
def test_blocked(provider):
    r=discover('IE','RESELLING',object(),provider=provider); assert r['status']=='BLOCKED' and not r['products'] and not r['queries']

@pytest.mark.parametrize('bad',[{},(),[{}]*1001])
def test_batch_bound(bad):
    with pytest.raises(ValueError): discover('IE','RESELLING',bad)

def test_empty(): assert discover('IE','RESELLING',[])['products']==[]

def test_category_filter(): assert all(p['category']=='home_storage' for p in discover('IE','RESELLING',categories=['home_storage'])['products'])

def test_pack_conflict():
    r=discover('IE','RESELLING'); assert r['products'][-1]['conflicts']==['PACK_COUNT_CONFLICT']

def test_conflicting_gtin():
    a=fixture('IE')[0]; b=dict(a,asin='B40B000099'); r=discover('IE','RESELLING',[a,b]); assert all('MULTIPLE_ASINS_FOR_GTIN' in p['conflicts'] for p in r['products'])

def test_irrelevant_conflict_not_hidden():
    a=fixture('IE')[0]; b=dict(a,title='irrelevant item',pack_count=2); assert discover('IE','RESELLING',[a,b])['products'][0]['status']=='REJECT_CONFLICT'

def test_token_boundary():
    a=dict(fixture('IE')[0],title='drawer organizers'); assert discover('IE','RESELLING',[a])['products'][0]['status']=='NO_RELEVANT_QUERY'

def test_missing_not_inferred():
    a=fixture('IE')[0]; b=dict(a,gtin=None); assert discover('IE','RESELLING',[a,b])['products'][0]['status']=='REVIEW_REQUIRED'

def test_no_raw_title(): assert 'title' not in discover('IE','RESELLING')['products'][0]

def test_deterministic():
    rows=fixture('IE'); assert discover('IE','RESELLING',rows)==discover('IE','RESELLING',list(reversed(rows)))

def test_no_network(monkeypatch):
    def fail(*a,**kw): raise AssertionError('network')
    monkeypatch.setattr(socket,'socket',fail); monkeypatch.setattr(socket,'getaddrinfo',fail)
    r=report(); assert r['query_routes']==72 and r['product_assessments']==20 and r['niche_routes']==8
    assert len(r['blocked_provider_routes'])==16
    for k,v in SAFETY.items(): assert r[k]==v
